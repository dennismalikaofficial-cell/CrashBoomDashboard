import os
import requests
import streamlit as st

BRIDGE_URL = os.environ.get("BRIDGE_URL", "http://127.0.0.1:8000").rstrip("/")
BRIDGE_SECRET = os.environ.get("BRIDGE_SECRET", "dennis_secret_998877")

SYMBOLS = [
    "GOLD",
    "EURUSD",
    "USDCHF",
    "USDCAD",
    "Volatility 75 Index",
    "Step Index",
    "Boom 500 Index",
]

st.set_page_config(page_title="MT5 Full Price-Action & Pips Alert Dashboard", layout="wide")
st.title("MT5 Full Price-Action & Pips Alert Dashboard")

try:
    health_resp = requests.get(f"{BRIDGE_URL}/health", timeout=5).json()
except Exception as exc:
    health_resp = {"ok": False, "error": str(exc)}

news_info = health_resp.get("news") or {}
if news_info.get("banner_text"):
    st.warning(news_info["banner_text"])

col_h1, col_h2, col_h3 = st.columns(3)
with col_h1:
    st.metric("Bridge API", "Online" if health_resp.get("ok") else "Offline")
with col_h2:
    st.metric("MT5 Terminal", "Connected" if health_resp.get("mt5_connected") else "Disconnected")
with col_h3:
    st.metric("Primary Symbol", "GOLD")

st.divider()

c1, c2 = st.columns([2, 1])
with c1:
    alert_symbol = st.selectbox("Symbol", options=SYMBOLS, index=0, key="pips_alert_symbol")
with c2:
    alert_channel = st.selectbox(
        "Delivery Channel",
        options=["BOTH", "WHATSAPP", "SMS"],
        index=0,
        key="pips_alert_channel",
    )

# Fetch live full price-action read for selected symbol
pa_signal = {}
try:
    pa_resp = requests.get(f"{BRIDGE_URL}/price_action/{requests.utils.quote(alert_symbol)}", timeout=8).json()
    if pa_resp.get("ok"):
        pa_signal = pa_resp.get("signal") or {}
except Exception:
    pa_signal = {}

if pa_signal:
    mtf = pa_signal.get("mtf_bias") or {}
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        st.metric("Direction / Entry", f"{pa_signal.get('action', 'BUY')} @ {pa_signal.get('action_price', '-')}")
    with m2:
        st.metric("HTF Alignment", pa_signal.get("htf_align_status", "N/A"))
    with m3:
        st.metric("Candle Pattern", pa_signal.get("candle_pattern", "N/A"))
    with m4:
        st.metric("Chart Structure", pa_signal.get("chart_pattern", "N/A"))

    st.caption(
        f"MTF Bias -> D1: {mtf.get('D1', '-')} | H4: {mtf.get('H4', '-')} | H1: {mtf.get('H1', '-')} "
        f"| TP1: +{pa_signal.get('tp1_pips', '-')}p | TP2: +{pa_signal.get('tp2_pips', '-')}p "
        f"| TP3: +{pa_signal.get('tp3_pips', '-')}p | SL: -{pa_signal.get('sl_pips', '-')}p"
    )

st.subheader("Send Pips Alert (WhatsApp / SMS)")
custom_msg = st.text_area(
    "Optional Custom Message (leave blank to send full action-price Pips / Entry / TP / SL)",
    value="",
    height=115,
    placeholder=(
        "GOLD BUY @ 2650.00\n"
        "1st TP: 2654.50 (+45.0 PIPS)\n"
        "2nd TP: 2659.00 (+90.0 PIPS)\n"
        "3rd TP: 2663.50 (+135.0 PIPS)\n"
        "SL: 2645.50 (-45.0 PIPS)"
    ),
    key="pips_alert_custom_msg",
)

if st.button("Send Pips Alert", type="primary", key="btn_send_pips_alert"):
    payload = {
        "secret": BRIDGE_SECRET,
        "symbol": alert_symbol,
        "channel": alert_channel,
        "custom_message": custom_msg,
    }
    try:
        resp = requests.post(f"{BRIDGE_URL}/send_pips_alert", json=payload, timeout=15)
        data = resp.json()
        if data.get("ok"):
            st.success(f"Pips alert dispatched for {data.get('symbol')} via {data.get('channel')}.")
        else:
            st.error(data.get("error") or "Alert dispatch failed — check provider environment variables.")

        if data.get("message"):
            st.code(data["message"], language="text")
        if data.get("results"):
            st.json(data["results"])
    except Exception as exc:
        st.error(f"Failed to reach bridge at {BRIDGE_URL}/send_pips_alert: {exc}")
