from datetime import datetime, timedelta
import re
import pandas as pd
import requests
import streamlit as st

BRIDGE_URL_DEFAULT = "http://127.0.0.1:8000"
BRIDGE_SECRET_DEFAULT = "dennis_secret_998877"

ALL_BOOM_CRASH = [
    "Boom 1000 Index",
    "Boom 500 Index",
    "Boom 300 Index",
    "Crash 1000 Index",
    "Crash 500 Index",
    "Crash 300 Index",
]

MAJOR_FOREX_PAIRS = ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "GOLD"]
ALL_ALERT_SYMBOLS = ALL_BOOM_CRASH + MAJOR_FOREX_PAIRS
CURRENCIES = ["USD", "EUR", "GBP", "JPY", "CHF", "XAU", "GOLD"]

FALLBACK_WEEKLY_SCHEDULE = {
    "Monday": ["Boom 1000 Index", "Crash 1000 Index", "EURUSD", "GBPUSD", "GOLD"],
    "Tuesday": ["Boom 500 Index", "Crash 500 Index", "USDJPY", "USDCHF", "GOLD"],
    "Wednesday": ["Boom 1000 Index", "Crash 500 Index", "EURUSD", "USDJPY", "GOLD"],
    "Thursday": ["Boom 500 Index", "Crash 1000 Index", "GBPUSD", "USDCHF", "GOLD"],
    "Friday": ["Boom 300 Index", "Crash 300 Index", "EURUSD", "GBPUSD", "GOLD"],
    "Saturday": ["Boom 1000 Index", "Crash 1000 Index", "USDJPY", "USDCHF", "GOLD"],
    "Sunday": ["Boom 500 Index", "Crash 500 Index", "EURUSD", "GBPUSD", "GOLD"],
}

st.set_page_config(page_title="Malika Action Price Edge", layout="wide")


def clean_bc_list(syms) -> list[str]:
    if not syms:
        return ["Boom 1000 Index", "Crash 1000 Index"]
    out = [s for s in syms if s in ALL_BOOM_CRASH]
    return out if out else ["Boom 1000 Index", "Crash 1000 Index"]


for k, v in {
    "last_payload": None,
    "last_sync_time": None,
    "last_alert_response": None,
    "alert_phones_raw": "",
    "alert_webhook_url": "",
    "alert_wa_token": "",
    "alert_wa_phone_id": "",
    "selected_pips_symbol": "Boom 1000 Index",
    "selected_sr_symbol": "Boom 500 Index",
    "selected_sr_tf": "Combined MTF",
    "show_pips_section": False,
    "show_sr_section": False,
    "show_alert_section": False,
    "show_positions_section": False,
    "show_logs_ledger_section": False,
    "cfg_hydrated": False,
    "cfg_auto_mode": False,
    "cfg_auto_refresh": True,
    "cfg_fx_auto": True,
    "cfg_auto_pick": True,
    "cfg_trend_only_pick": True,
    "cfg_pick_cadence": "HOURLY",
    "cfg_pick_count": 2,
    "cfg_use_schedule": True,
    "cfg_news_on": True,
    "cfg_news_pre_min": 60,
    "cfg_news_post_min": 15,
    "cfg_news_block_bc": False,
    "cfg_news_events": [
        {
            "id": "ev_15m",
            "currency": "USD",
            "title": "High-Impact USD News",
            "time_hhmm": (datetime.now() + timedelta(minutes=15)).strftime("%H:%M"),
            "impact": "HIGH",
            "enabled": False,
        }
    ],
    "cfg_htf_trend_on": True,
    "cfg_htf_primary": "H1",
    "cfg_htf_confirm_h4_d1": True,
    "cfg_m1_pullback_filter": True,
    "cfg_min_spike_score": 62,
    "cfg_min_fx_score": 65,
    "cfg_cooldown_bars": 5,
    "cfg_h1_sl_tp_on": True,
    "cfg_h1_sl_mult": 1.2,
    "cfg_h1_tp_rr": 2.0,
    "cfg_trail_sl_on": True,
    "cfg_trail_start_usd": 0.50,
    "cfg_trail_step_usd": 0.25,
    "cfg_lot": 0.20,
    "cfg_fx_lot": 0.05,
    "cfg_symbols": ["Boom 1000 Index", "Crash 1000 Index"],
    "today_ledger_only": True,
    "telem_filter": "All Markets",
}.items():
    if k not in st.session_state:
        st.session_state[k] = v


def pill_html(label: str, is_on: bool, detail: str = "", accent: str = "emerald") -> str:
    state_txt = f"ON{f' ({detail})' if detail else ''}" if is_on else "OFF"
    cls = f"pill-on-{accent}" if is_on else "pill-off"
    icon = "⚡" if (is_on and accent == "amber") else ("🟢" if is_on else "⚪")
    return f'<span class="{cls}">{icon} {label}: {state_txt}</span>'


def parse_phone_numbers(raw_text: str, uploaded_file=None) -> list[str]:
    chunks = []
    if raw_text:
        chunks.append(raw_text)
    if uploaded_file is not None:
        try:
            content = uploaded_file.getvalue().decode("utf-8", errors="ignore")
            chunks.append(content)
        except Exception:
            pass

    joined = "\n".join(chunks)
    tokens = re.split(r"[\s,;\t\r\n]+", joined)
    cleaned: list[str] = []
    seen = set()
    for tok in tokens:
        t = re.sub(r"[^\d+]", "", tok.strip())
        digits_only = re.sub(r"\D", "", t)
        if len(digits_only) >= 7:
            normalized = f"+{digits_only}" if t.startswith("+") else digits_only
            if normalized not in seen:
                seen.add(normalized)
                cleaned.append(normalized)
    return cleaned


def build_default_alert_message(symbol: str, info: dict) -> str:
    action = str(info.get("action") or "WAIT").upper()
    entry_px = info.get("action_price", info.get("rec_entry", "-"))
    sl_px = info.get("rec_sl_price", "-")
    sl_pips = info.get("sl_pips", 0)
    tp1_px = info.get("rec_tp1_price", "-")
    tp1_pips = info.get("tp1_pips", 0)
    tp2_px = info.get("rec_tp2_price", "-")
    tp2_pips = info.get("tp2_pips", 0)
    tp3_px = info.get("rec_tp3_price", "-")
    tp3_pips = info.get("tp3_pips", 0)
    return (
        f"⚡ {symbol} | {action}\n"
        f"Entry: {entry_px}\n"
        f"SL: {sl_px} (-{sl_pips} pips)\n"
        f"TP1: {tp1_px} (+{tp1_pips} pips)\n"
        f"TP2: {tp2_px} (+{tp2_pips} pips)\n"
        f"TP3: {tp3_px} (+{tp3_pips} pips)"
    )


def normalize_state_payload(raw: dict) -> dict:
    if not isinstance(raw, dict):
        return {"status": "disconnected"}
    if "status" not in raw:
        raw["status"] = "connected" if raw.get("mt5_connected") else "disconnected"
    if "active_symbols" not in raw:
        raw["active_symbols"] = raw.get("picked_symbols") or raw.get("symbols") or ["Boom 1000 Index", "Crash 1000 Index"]
    if "active_fx_symbols" not in raw:
        raw["active_fx_symbols"] = raw.get("picked_fx_symbols") or ["EURUSD", "GBPUSD", "GOLD"]
    return raw


def hydrate_from_payload(payload: dict, force: bool = False):
    if not payload or payload.get("status") != "connected":
        return
    if st.session_state.get("cfg_hydrated") and not force:
        return

    bool_map = {
        "auto_mode": "cfg_auto_mode",
        "forex_auto_enabled": "cfg_fx_auto",
        "auto_pick_enabled": "cfg_auto_pick",
        "trend_only_pick": "cfg_trend_only_pick",
        "use_daily_schedule": "cfg_use_schedule",
        "news_guard_enabled": "cfg_news_on",
        "news_block_boom_crash": "cfg_news_block_bc",
        "htf_trend_enabled": "cfg_htf_trend_on",
        "htf_confirm_h4_d1": "cfg_htf_confirm_h4_d1",
        "m1_pullback_filter": "cfg_m1_pullback_filter",
        "h1_sl_tp_enabled": "cfg_h1_sl_tp_on",
        "trailing_sl_enabled": "cfg_trail_sl_on",
    }
    for p_key, s_key in bool_map.items():
        if p_key in payload:
            st.session_state[s_key] = bool(payload[p_key])

    if "news_pre_lock_minutes" in payload:
        st.session_state["cfg_news_pre_min"] = max(1, int(payload["news_pre_lock_minutes"]))
    if "news_post_lock_minutes" in payload:
        st.session_state["cfg_news_post_min"] = max(0, int(payload["news_post_lock_minutes"]))
    if isinstance(payload.get("news_events"), list) and payload["news_events"]:
        st.session_state["cfg_news_events"] = list(payload["news_events"])

    if payload.get("auto_pick_cadence") in ("MINUTE", "HOURLY", "DAILY"):
        st.session_state["cfg_pick_cadence"] = payload["auto_pick_cadence"]
    if "auto_pick_count" in payload:
        st.session_state["cfg_pick_count"] = max(1, min(int(payload["auto_pick_count"]), 2))
    if payload.get("htf_primary") in ("H1", "H4", "D1"):
        st.session_state["cfg_htf_primary"] = payload["htf_primary"]
    if "min_spike_score" in payload:
        st.session_state["cfg_min_spike_score"] = max(45, min(int(payload["min_spike_score"]), 95))
    if "min_fx_score" in payload:
        st.session_state["cfg_min_fx_score"] = max(45, min(int(payload["min_fx_score"]), 95))
    if "cooldown_bars" in payload:
        st.session_state["cfg_cooldown_bars"] = max(0, min(int(payload["cooldown_bars"]), 60))
    if "h1_sl_atr_mult" in payload:
        st.session_state["cfg_h1_sl_mult"] = float(payload["h1_sl_atr_mult"])
    if "h1_tp_rr" in payload:
        st.session_state["cfg_h1_tp_rr"] = float(payload["h1_tp_rr"])
    if "trail_start_dollars" in payload:
        st.session_state["cfg_trail_start_usd"] = float(payload["trail_start_dollars"])
    if "trail_step_dollars" in payload:
        st.session_state["cfg_trail_step_usd"] = float(payload["trail_step_dollars"])
    if "lot" in payload:
        st.session_state["cfg_lot"] = float(payload["lot"])
    if "fx_lot" in payload:
        st.session_state["cfg_fx_lot"] = float(payload["fx_lot"])
    if (
        payload.get("active_symbols")
        and not st.session_state.get("cfg_auto_pick")
        and not st.session_state.get("cfg_use_schedule")
    ):
        st.session_state["cfg_symbols"] = clean_bc_list(payload["active_symbols"])

    st.session_state["cfg_hydrated"] = True


def fetch_status(
    bridge_url: str,
    bridge_secret: str,
    symbols: list[str],
    use_sched: bool,
    timeout: int,
    force_hydrate: bool = False,
):
    base_url = bridge_url.rstrip("/")
    try:
        r = requests.get(f"{base_url}/state", timeout=timeout)
        r.raise_for_status()
        payload = normalize_state_payload(r.json())
    except Exception:
        r = requests.get(
            f"{base_url}/status",
            params={
                "secret": bridge_secret,
                "symbols": ",".join(clean_bc_list(symbols)),
                "timeframe": "M1",
                "use_daily_schedule": use_sched,
            },
            timeout=timeout,
        )
        r.raise_for_status()
        payload = normalize_state_payload(r.json())

    st.session_state["last_payload"] = payload
    if payload.get("status") == "connected":
        st.session_state["last_sync_time"] = datetime.now().strftime("%H:%M:%S")
    hydrate_from_payload(payload, force=force_hydrate)
    return payload


def push_mode_settings(
    bridge_url: str,
    bridge_secret: str,
    active_symbols: list[str],
    timeout: int,
    force_repick: bool = False,
):
    base_url = bridge_url.rstrip("/")
    body = {
        "secret": bridge_secret,
        "auto_mode": bool(st.session_state["cfg_auto_mode"]),
        "forex_auto_enabled": bool(st.session_state["cfg_fx_auto"]),
        "auto_pick_enabled": bool(st.session_state["cfg_auto_pick"]),
        "trend_only_pick": bool(st.session_state["cfg_trend_only_pick"]),
        "auto_pick_cadence": st.session_state["cfg_pick_cadence"],
        "auto_pick_count": int(st.session_state["cfg_pick_count"]),
        "force_repick": bool(force_repick),
        "use_daily_schedule": bool(st.session_state["cfg_use_schedule"]),
        "use_session_window": False,
        "news_guard_enabled": bool(st.session_state["cfg_news_on"]),
        "news_pre_lock_minutes": int(st.session_state["cfg_news_pre_min"]),
        "news_post_lock_minutes": int(st.session_state["cfg_news_post_min"]),
        "news_block_boom_crash": bool(st.session_state["cfg_news_block_bc"]),
        "news_events": list(st.session_state["cfg_news_events"]),
        "htf_trend_enabled": bool(st.session_state["cfg_htf_trend_on"]),
        "htf_primary": st.session_state["cfg_htf_primary"],
        "htf_confirm_h4_d1": bool(st.session_state["cfg_htf_confirm_h4_d1"]),
        "m1_pullback_filter": bool(st.session_state["cfg_m1_pullback_filter"]),
        "min_spike_score": int(st.session_state["cfg_min_spike_score"]),
        "min_fx_score": int(st.session_state["cfg_min_fx_score"]),
        "cooldown_bars": int(st.session_state["cfg_cooldown_bars"]),
        "h1_sl_tp_enabled": bool(st.session_state["cfg_h1_sl_tp_on"]),
        "h1_sl_atr_mult": float(st.session_state["cfg_h1_sl_mult"]),
        "h1_tp_rr": float(st.session_state["cfg_h1_tp_rr"]),
        "use_recommended_sl_tp": True,
        "use_recommended_lot": False,
        "trailing_sl_enabled": bool(st.session_state["cfg_trail_sl_on"]),
        "trail_start_dollars": float(st.session_state["cfg_trail_start_usd"]),
        "trail_step_dollars": float(st.session_state["cfg_trail_step_usd"]),
        "max_concurrent_symbols": 4,
        "symbols": clean_bc_list(active_symbols),
        "timeframe": "M1",
        "lot": float(st.session_state["cfg_lot"]),
        "fx_lot": float(st.session_state["cfg_fx_lot"]),
    }
    try:
        r = requests.post(f"{base_url}/mode", json=body, timeout=timeout)
        if r.status_code == 404:
            r = requests.post(f"{base_url}/set_mode", json=body, timeout=timeout)
        return r.json()
    except Exception:
        r = requests.post(f"{base_url}/set_mode", json=body, timeout=timeout)
        return r.json()


def dispatch_bulk_pips_alert(
    bridge_url: str,
    bridge_secret: str,
    symbol: str,
    channel: str,
    phones: list[str],
    custom_message: str,
    telem_info: dict,
    timeout: int,
    webhook_url: str = "",
    wa_token: str = "",
    wa_phone_id: str = "",
) -> dict:
    if not phones:
        res_err = {
            "ok": False,
            "error": "Add at least 1 phone number (1 to 1,000+ supported) before sending.",
            "symbol": symbol,
            "channel": channel,
            "total_phones": 0,
            "sent_count": 0,
            "failed_count": 0,
            "results": [],
        }
        st.session_state["last_alert_response"] = res_err
        return res_err

    msg_text = (custom_message or "").strip() or build_default_alert_message(symbol, telem_info or {})
    per_phone_results = []
    sent_count = 0
    failed_count = 0
    bridge_gateway_missing = False

    for phone in phones:
        one_ok = False
        one_detail = ""
        try:
            r = requests.post(
                f"{bridge_url.rstrip('/')}/send_pips_alert",
                json={
                    "secret": bridge_secret,
                    "symbol": symbol,
                    "channel": channel,
                    "phone_number": phone,
                    "custom_message": msg_text,
                },
                timeout=timeout,
            )
            data = r.json() if r.content else {}
            if data.get("ok"):
                one_ok = True
                one_detail = "Sent via bridge"
            else:
                one_detail = data.get("error") or str(data.get("results") or "Bridge rejected")
                if "not configured" in one_detail.lower():
                    bridge_gateway_missing = True
        except Exception as exc:
            one_detail = f"Bridge request error: {exc}"

        # Direct client fallback if user supplied Webhook or Meta WhatsApp credentials in app.py
        if not one_ok and (webhook_url.strip() or (wa_token.strip() and wa_phone_id.strip())):
            try:
                if webhook_url.strip():
                    wr = requests.post(
                        webhook_url.strip(),
                        json={
                            "symbol": symbol,
                            "channel": channel,
                            "phone_number": phone,
                            "message": msg_text,
                            "timestamp": datetime.now().isoformat(),
                        },
                        timeout=timeout,
                    )
                    if 200 <= wr.status_code < 300:
                        one_ok = True
                        one_detail = f"Sent via webhook ({wr.status_code})"
                    else:
                        one_detail = f"Webhook status {wr.status_code}"
                elif wa_token.strip() and wa_phone_id.strip() and channel in ("BOTH", "WHATSAPP"):
                    wa_r = requests.post(
                        f"https://graph.facebook.com/v20.0/{wa_phone_id.strip()}/messages",
                        headers={
                            "Authorization": f"Bearer {wa_token.strip()}",
                            "Content-Type": "application/json",
                        },
                        json={
                            "messaging_product": "whatsapp",
                            "to": phone.lstrip("+"),
                            "type": "text",
                            "text": {"body": msg_text},
                        },
                        timeout=timeout,
                    )
                    if 200 <= wa_r.status_code < 300:
                        one_ok = True
                        one_detail = "Sent via WhatsApp Cloud API"
                    else:
                        one_detail = f"WhatsApp API status {wa_r.status_code}: {wa_r.text[:160]}"
            except Exception as exc:
                one_detail = f"Direct gateway error: {exc}"

        if one_ok:
            sent_count += 1
        else:
            failed_count += 1

        per_phone_results.append({"phone": phone, "ok": one_ok, "detail": one_detail})

    summary_err = ""
    if failed_count > 0:
        if bridge_gateway_missing and not webhook_url.strip() and not (wa_token.strip() and wa_phone_id.strip()):
            summary_err = (
                f"Sent {sent_count}/{len(phones)} — {failed_count} failed because no WhatsApp/SMS gateway is configured on the bridge or in Gateway Settings below."
            )
        else:
            summary_err = f"Sent {sent_count}/{len(phones)} ({failed_count} failed)."

    res_out = {
        "ok": sent_count > 0 and failed_count == 0,
        "partial": sent_count > 0 and failed_count > 0,
        "error": summary_err,
        "symbol": symbol,
        "channel": channel,
        "total_phones": len(phones),
        "sent_count": sent_count,
        "failed_count": failed_count,
        "message": msg_text,
        "results": per_phone_results,
    }
    st.session_state["last_alert_response"] = res_out
    return res_out


def render_alert_feedback(res_json: dict | None):
    if not res_json:
        return
    total_p = res_json.get("total_phones", 0)
    sent_p = res_json.get("sent_count", 0)
    if res_json.get("ok"):
        st.success(f"Sent {res_json.get('symbol', '')} ({res_json.get('channel', '')}) to {sent_p}/{total_p} recipient(s).")
    elif res_json.get("partial"):
        st.warning(res_json.get("error") or f"Partial delivery: {sent_p}/{total_p} sent.")
    else:
        st.error(res_json.get("error") or "Message delivery failed.")

    if res_json.get("message"):
        st.code(res_json["message"], language="text")

    results_list = res_json.get("results") or []
    if results_list:
        preview_df = pd.DataFrame(results_list[:50])
        st.dataframe(preview_df, use_container_width=True, hide_index=True)
        if len(results_list) > 50:
            st.caption(f"Showing first 50 of {len(results_list)} delivery results.")


def render_pips_breakdown_panel(symbol: str, info: dict):
    action = str(info.get("action") or "WAIT").upper()
    entry_px = info.get("action_price", info.get("rec_entry", "-"))
    sl_px = info.get("rec_sl_price", "-")
    sl_pips = info.get("sl_pips", 0)
    tp1_px = info.get("rec_tp1_price", "-")
    tp1_pips = info.get("tp1_pips", 0)
    tp2_px = info.get("rec_tp2_price", "-")
    tp2_pips = info.get("tp2_pips", 0)
    tp3_px = info.get("rec_tp3_price", "-")
    tp3_pips = info.get("tp3_pips", 0)

    st.markdown(f"#### 📏 Pips Breakdown — {symbol} ({action})")
    p1, p2, p3, p4, p5 = st.columns(5)
    with p1:
        st.metric("Entry", f"{entry_px}", delta="0.0 pips")
    with p2:
        st.metric("SL", f"{sl_px}", delta=f"-{sl_pips} pips", delta_color="inverse")
    with p3:
        st.metric("TP 1", f"{tp1_px}", delta=f"+{tp1_pips} pips")
    with p4:
        st.metric("TP 2", f"{tp2_px}", delta=f"+{tp2_pips} pips")
    with p5:
        st.metric("TP 3", f"{tp3_px}", delta=f"+{tp3_pips} pips")

    pips_df = pd.DataFrame(
        [
            {"Level": "Entry", "Price": entry_px, "Pips": 0.0},
            {"Level": "SL", "Price": sl_px, "Pips": f"-{sl_pips}"},
            {"Level": "TP 1", "Price": tp1_px, "Pips": f"+{tp1_pips}"},
            {"Level": "TP 2", "Price": tp2_px, "Pips": f"+{tp2_pips}"},
            {"Level": "TP 3", "Price": tp3_px, "Pips": f"+{tp3_pips}"},
        ]
    )
    st.dataframe(pips_df, use_container_width=True, hide_index=True)


def render_sr_levels_panel(symbol: str, info: dict, selected_tf: str):
    sr_data = info.get("sr_levels") or {}
    curr_px = sr_data.get("current_px", info.get("action_price", "-"))
    if selected_tf == "Combined MTF":
        bucket = sr_data.get("combined") or {"resistance": [], "support": []}
    else:
        bucket = (sr_data.get("timeframes") or {}).get(selected_tf) or {"resistance": [], "support": []}

    res_items = bucket.get("resistance") or []
    sup_items = bucket.get("support") or []

    st.markdown(f"#### 📊 Support & Resistance Lines — {symbol} ({selected_tf}) · Current Px: `{curr_px}`")
    sr_c1, sr_c2 = st.columns(2)
    with sr_c1:
        st.markdown("**Resistance (R1–R3 Above Price)**")
        if res_items:
            r_rows = [
                {
                    "Level": r.get("label", f"R{i+1}"),
                    "Price": r.get("price"),
                    "Distance": f"+{r.get('pips', 0)}p",
                    "Strength": r.get("strength", "Weak"),
                    "Touches": r.get("touches", 1),
                }
                for i, r in enumerate(res_items)
            ]
            st.dataframe(pd.DataFrame(r_rows), use_container_width=True, hide_index=True)
        else:
            st.caption("No resistance levels above current price in this view.")

    with sr_c2:
        st.markdown("**Support (S1–S3 Below Price)**")
        if sup_items:
            s_rows = [
                {
                    "Level": s.get("label", f"S{i+1}"),
                    "Price": s.get("price"),
                    "Distance": f"-{s.get('pips', 0)}p",
                    "Strength": s.get("strength", "Weak"),
                    "Touches": s.get("touches", 1),
                }
                for i, s in enumerate(sup_items)
            ]
            st.dataframe(pd.DataFrame(s_rows), use_container_width=True, hide_index=True)
        else:
            st.caption("No support levels below current price in this view.")


with st.sidebar:
    st.markdown("### 🎛️ Control Center")

    with st.popover("🔐 MT5 Login & Bridge", use_container_width=True):
        bridge_url = st.text_input("Bridge URL", value=BRIDGE_URL_DEFAULT)
        bridge_secret = st.text_input("Bridge Secret Key", value=BRIDGE_SECRET_DEFAULT, type="password")
        req_timeout = st.slider("Timeout (sec)", min_value=5, max_value=45, value=15)
        st.divider()
        acc_type = st.radio("Environment", ["DEMO", "LIVE"], horizontal=True)
        login_id = st.number_input("Account ID", value=41028777, step=1)
        password = st.text_input("Password", type="password")
        server = st.text_input("Server", value="Deriv-Demo" if acc_type == "DEMO" else "Deriv-Server")
        if st.button("Connect / Login MT5", use_container_width=True):
            try:
                r = requests.post(
                    f"{bridge_url.rstrip('/')}/login",
                    json={
                        "secret": bridge_secret,
                        "login": int(login_id),
                        "password": password,
                        "account_type": acc_type,
                        "server": server,
                        "save_login": True,
                    },
                    timeout=req_timeout,
                )
                data = r.json()
                if data.get("status") == "success":
                    st.success(data.get("message", "Connected"))
                else:
                    st.error(data.get("message", "Login failed"))
            except Exception as exc:
                st.error(f"Bridge error: {exc}")

    auto_spike_val = st.toggle("⚡ Auto Execution (B/C M1 + FX/GOLD H1)", value=bool(st.session_state["cfg_auto_mode"]))
    if auto_spike_val != bool(st.session_state["cfg_auto_mode"]):
        st.session_state["cfg_auto_mode"] = auto_spike_val
        try:
            push_mode_settings(
                bridge_url, bridge_secret, st.session_state["cfg_symbols"], req_timeout, force_repick=True
            )
            fetch_status(
                bridge_url,
                bridge_secret,
                st.session_state["cfg_symbols"],
                st.session_state["cfg_use_schedule"],
                req_timeout,
                force_hydrate=True,
            )
        except Exception as exc:
            st.error(f"Toggle update failed: {exc}")

    with st.popover("📰 Forex News Guard", use_container_width=True):
        st.session_state["cfg_news_on"] = st.toggle(
            "Enable Forex News Lockout", value=st.session_state["cfg_news_on"]
        )
        n1, n2 = st.columns(2)
        with n1:
            st.session_state["cfg_news_pre_min"] = st.number_input(
                "Lock Before (min)", min_value=1, max_value=240, value=int(st.session_state["cfg_news_pre_min"]), step=5
            )
        with n2:
            st.session_state["cfg_news_post_min"] = st.number_input(
                "Lock After (min)", min_value=0, max_value=120, value=int(st.session_state["cfg_news_post_min"]), step=5
            )
        st.session_state["cfg_news_block_bc"] = st.toggle(
            "Also Pause Boom/Crash During News", value=st.session_state["cfg_news_block_bc"]
        )

        st.divider()
        st.markdown("**Quick-Arm Test Alert**")
        q_col1, q_col2 = st.columns(2)
        with q_col1:
            if st.button("⏱️ Test 15m Alert", use_container_width=True):
                t_15 = (datetime.now() + timedelta(minutes=15)).strftime("%H:%M")
                st.session_state["cfg_news_events"] = [
                    {
                        "id": "test_15m",
                        "currency": "USD",
                        "title": "USD News (15m Window)",
                        "time_hhmm": t_15,
                        "impact": "HIGH",
                        "enabled": True,
                    }
                ]
                try:
                    push_mode_settings(bridge_url, bridge_secret, st.session_state["cfg_symbols"], req_timeout)
                    st.success(f"Armed 15m USD alert for {t_15}")
                except Exception as exc:
                    st.error(f"Failed: {exc}")
        with q_col2:
            if st.button("⏱️ Test 1h Alert", use_container_width=True):
                t_60 = (datetime.now() + timedelta(minutes=60)).strftime("%H:%M")
                st.session_state["cfg_news_events"] = [
                    {
                        "id": "test_60m",
                        "currency": "GBP",
                        "title": "GBP News (1h Window)",
                        "time_hhmm": t_60,
                        "impact": "HIGH",
                        "enabled": True,
                    }
                ]
                try:
                    push_mode_settings(bridge_url, bridge_secret, st.session_state["cfg_symbols"], req_timeout)
                    st.success(f"Armed 1h GBP alert for {t_60}")
                except Exception as exc:
                    st.error(f"Failed: {exc}")

        st.divider()
        st.markdown("**Add Custom News Event**")
        new_ccy = st.selectbox("Currency", CURRENCIES, index=0)
        new_title = st.text_input("Event Name", value="NFP / CPI / Rate Decision")
        new_time = st.text_input("Event Time (HH:MM, 24h)", value=(datetime.now() + timedelta(minutes=15)).strftime("%H:%M"))
        new_active = st.checkbox("Active Now", value=True)

        if st.button("➕ Save News Event & Sync", use_container_width=True):
            ev_list = list(st.session_state.get("cfg_news_events") or [])
            ev_list.append(
                {
                    "id": f"ev_{int(datetime.now().timestamp())}",
                    "currency": new_ccy,
                    "title": new_title.strip() or f"{new_ccy} News",
                    "time_hhmm": new_time.strip(),
                    "impact": "HIGH",
                    "enabled": bool(new_active),
                }
            )
            st.session_state["cfg_news_events"] = ev_list
            try:
                push_mode_settings(bridge_url, bridge_secret, st.session_state["cfg_symbols"], req_timeout)
                fetch_status(
                    bridge_url, bridge_secret, st.session_state["cfg_symbols"], st.session_state["cfg_use_schedule"], req_timeout, force_hydrate=True
                )
                st.success("News event saved")
            except Exception as exc:
                st.error(f"Save failed: {exc}")

        st.divider()
        st.markdown("**Scheduled Events**")
        updated_events = []
        for idx, ev in enumerate(st.session_state.get("cfg_news_events") or []):
            en = st.checkbox(
                f"{ev.get('currency', 'USD')} @ {ev.get('time_hhmm', '--:--')} — {ev.get('title', 'News')}",
                value=bool(ev.get("enabled", True)),
                key=f"news_ev_en_{idx}_{ev.get('id', idx)}",
            )
            updated_events.append({**ev, "enabled": en})
        st.session_state["cfg_news_events"] = updated_events

        c_ev1, c_ev2 = st.columns(2)
        with c_ev1:
            if st.button("Apply News Guard", use_container_width=True):
                try:
                    push_mode_settings(bridge_url, bridge_secret, st.session_state["cfg_symbols"], req_timeout)
                    st.success("News guard updated")
                except Exception as exc:
                    st.error(f"Failed: {exc}")
        with c_ev2:
            if st.button("Clear Events", use_container_width=True):
                st.session_state["cfg_news_events"] = []
                try:
                    push_mode_settings(bridge_url, bridge_secret, st.session_state["cfg_symbols"], req_timeout)
                    st.success("Cleared")
                except Exception as exc:
                    st.error(f"Failed: {exc}")

    with st.popover("🔄 Unified Schedule & Top Priorities", use_container_width=True):
        st.session_state["cfg_auto_pick"] = st.toggle(
            "Auto-Pick Top Action-Price Pairs",
            value=st.session_state["cfg_auto_pick"],
        )
        st.session_state["cfg_trend_only_pick"] = st.toggle(
            "Prioritize Aligned Trends Only",
            value=st.session_state["cfg_trend_only_pick"],
        )
        cad_opts = ["MINUTE", "HOURLY", "DAILY"]
        st.session_state["cfg_pick_cadence"] = st.selectbox(
            "Scanner Cadence",
            options=cad_opts,
            index=cad_opts.index(st.session_state["cfg_pick_cadence"]),
        )
        st.session_state["cfg_pick_count"] = st.radio(
            "Top B/C Pairs Count",
            options=[1, 2],
            index=1 if int(st.session_state["cfg_pick_count"]) == 2 else 0,
            horizontal=True,
        )
        st.divider()
        st.session_state["cfg_use_schedule"] = st.toggle(
            "Daily Rotation Priority (Boom/Crash + Forex + GOLD)",
            value=st.session_state["cfg_use_schedule"],
        )
        today_name = datetime.now().strftime("%A")
        st.caption(f"Today ({today_name}) Schedule: {', '.join(FALLBACK_WEEKLY_SCHEDULE.get(today_name, []))}")

        if not st.session_state["cfg_auto_pick"]:
            picked = st.multiselect(
                "Manual B/C Pairs",
                options=ALL_BOOM_CRASH,
                default=clean_bc_list(st.session_state["cfg_symbols"]),
            )
            st.session_state["cfg_symbols"] = clean_bc_list(picked)

        if st.button("Apply & Re-Pick Now", use_container_width=True):
            try:
                push_mode_settings(
                    bridge_url, bridge_secret, st.session_state["cfg_symbols"], req_timeout, force_repick=True
                )
                fetch_status(
                    bridge_url,
                    bridge_secret,
                    st.session_state["cfg_symbols"],
                    st.session_state["cfg_use_schedule"],
                    req_timeout,
                    force_hydrate=True,
                )
                st.success("Unified schedule & top priorities synced")
            except Exception as exc:
                st.error(f"Failed: {exc}")

    with st.popover("🧭 Action Price Rules (B/C M1 & FX/GOLD H1)", use_container_width=True):
        st.markdown("**Boom & Crash (D1+H4+H1 Agree → M1 Entry)**")
        st.session_state["cfg_min_spike_score"] = st.slider(
            "Min Boom/Crash Score (M1)",
            min_value=50,
            max_value=90,
            value=int(st.session_state["cfg_min_spike_score"]),
            step=2,
        )
        st.session_state["cfg_lot"] = st.number_input(
            "Boom/Crash Lot", min_value=0.01, max_value=10.0, value=float(st.session_state["cfg_lot"]), step=0.01
        )

        st.divider()
        st.markdown("**Major Forex & GOLD (EURUSD, GBPUSD, USDJPY, USDCHF, GOLD — D1+H4+H1 Agree → H1 Entry)**")
        st.session_state["cfg_fx_auto"] = st.toggle(
            "Auto-Trade Major FX & GOLD on H1 Align", value=st.session_state["cfg_fx_auto"]
        )
        st.session_state["cfg_min_fx_score"] = st.slider(
            "Min Forex / GOLD H1 Score",
            min_value=50,
            max_value=90,
            value=int(st.session_state["cfg_min_fx_score"]),
            step=2,
        )
        st.session_state["cfg_fx_lot"] = st.number_input(
            "Major FX / GOLD Lot", min_value=0.01, max_value=10.0, value=float(st.session_state["cfg_fx_lot"]), step=0.01
        )

        st.divider()
        st.markdown("**Action Price SL / TP & Trailing Lock**")
        st.session_state["cfg_cooldown_bars"] = st.slider(
            "Cooldown (Bars)", min_value=0, max_value=30, value=int(st.session_state["cfg_cooldown_bars"])
        )
        st.session_state["cfg_h1_sl_tp_on"] = st.toggle(
            "Auto Action-Price SL & TP", value=st.session_state["cfg_h1_sl_tp_on"]
        )
        s1, s2 = st.columns(2)
        with s1:
            st.session_state["cfg_h1_sl_mult"] = st.number_input(
                "SL Range Mult", min_value=0.3, max_value=5.0, value=float(st.session_state["cfg_h1_sl_mult"]), step=0.1
            )
        with s2:
            st.session_state["cfg_h1_tp_rr"] = st.number_input(
                "2nd TP R:R", min_value=0.5, max_value=10.0, value=float(st.session_state["cfg_h1_tp_rr"]), step=0.25
            )
        st.session_state["cfg_trail_sl_on"] = st.toggle(
            "Trailing Profit Lock ($)", value=st.session_state["cfg_trail_sl_on"]
        )
        t1, t2 = st.columns(2)
        with t1:
            st.session_state["cfg_trail_start_usd"] = st.number_input(
                "Lock Start ($)", min_value=0.10, max_value=200.0, value=float(st.session_state["cfg_trail_start_usd"]), step=0.10
            )
        with t2:
            st.session_state["cfg_trail_step_usd"] = st.number_input(
                "Trail Step ($)", min_value=0.05, max_value=100.0, value=float(st.session_state["cfg_trail_step_usd"]), step=0.05
            )

        if st.button("Apply Action Price Settings", use_container_width=True):
            try:
                push_mode_settings(
                    bridge_url, bridge_secret, st.session_state["cfg_symbols"], req_timeout, force_repick=True
                )
                fetch_status(
                    bridge_url,
                    bridge_secret,
                    st.session_state["cfg_symbols"],
                    st.session_state["cfg_use_schedule"],
                    req_timeout,
                    force_hydrate=True,
                )
                st.success("Applied")
            except Exception as exc:
                st.error(f"Failed: {exc}")

    with st.popover("🎯 Manual Order / Close All", use_container_width=True):
        manual_choices = ALL_ALERT_SYMBOLS
        order_sym = st.selectbox("Pair (Boom/Crash M1 or Major FX / GOLD H1)", options=manual_choices, index=0)
        default_side_idx = 0 if "BOOM" in order_sym.upper() else (1 if "CRASH" in order_sym.upper() else 0)
        order_side = st.radio("Side", ["BUY", "SELL"], index=default_side_idx, horizontal=True)
        default_lot_val = (
            float(st.session_state["cfg_fx_lot"])
            if order_sym in MAJOR_FOREX_PAIRS
            else float(st.session_state["cfg_lot"])
        )
        order_lot = st.number_input("Lot", min_value=0.01, max_value=10.0, value=default_lot_val, step=0.01)
        if st.button("🚀 Place Order @ Action Px", use_container_width=True):
            try:
                r = requests.post(
                    f"{bridge_url.rstrip('/')}/trade",
                    json={
                        "secret": bridge_secret,
                        "symbol": order_sym,
                        "action": order_side,
                        "lot": float(order_lot),
                    },
                    timeout=req_timeout,
                )
                st.info(r.json().get("message", "Submitted"))
            except Exception as exc:
                st.error(f"Order error: {exc}")
        if st.button("🛑 Close All Bot Trades", use_container_width=True):
            try:
                r = requests.post(
                    f"{bridge_url.rstrip('/')}/close_all", json={"secret": bridge_secret}, timeout=req_timeout
                )
                st.warning(f"Closed {r.json().get('closed', 0)} trade(s)")
            except Exception as exc:
                st.error(f"Close all error: {exc}")

    st.divider()
    st.session_state["cfg_auto_refresh"] = st.toggle(
        "🔄 Auto-Refresh (3s)", value=bool(st.session_state["cfg_auto_refresh"])
    )


@st.fragment(run_every=3 if st.session_state.get("cfg_auto_refresh") else None)
def render_live_dashboard():
    try:
        fetch_status(
            bridge_url,
            bridge_secret,
            st.session_state["cfg_symbols"],
            st.session_state["cfg_use_schedule"],
            req_timeout,
        )
    except Exception as exc:
        if st.session_state.get("last_payload") is None:
            st.error(f"Bridge connection waiting: {exc}")

    payload = st.session_state.get("last_payload")
    live_auto = payload.get("auto_mode", st.session_state["cfg_auto_mode"]) if payload else st.session_state["cfg_auto_mode"]
    live_fx_auto = payload.get("forex_auto_enabled", st.session_state["cfg_fx_auto"]) if payload else st.session_state["cfg_fx_auto"]
    live_pick = payload.get("auto_pick_enabled", st.session_state["cfg_auto_pick"]) if payload else st.session_state["cfg_auto_pick"]
    live_rot = payload.get("use_daily_schedule", st.session_state["cfg_use_schedule"]) if payload else st.session_state["cfg_use_schedule"]
    live_news_on = payload.get("news_guard_enabled", st.session_state["cfg_news_on"]) if payload else st.session_state["cfg_news_on"]
    news_status = payload.get("news_status", {}) if payload else {}
    live_htf_on = payload.get("htf_trend_enabled", st.session_state["cfg_htf_trend_on"]) if payload else st.session_state["cfg_htf_trend_on"]
    live_h1_sl_tp = payload.get("h1_sl_tp_enabled", st.session_state["cfg_h1_sl_tp_on"]) if payload else st.session_state["cfg_h1_sl_tp_on"]
    live_trail_sl = payload.get("trailing_sl_enabled", st.session_state["cfg_trail_sl_on"]) if payload else st.session_state["cfg_trail_sl_on"]
    live_active_syms = payload.get("active_symbols") if (payload and payload.get("active_symbols")) else st.session_state["cfg_symbols"]
    live_active_fx = payload.get("active_fx_symbols") if (payload and payload.get("active_fx_symbols")) else ["EURUSD", "GBPUSD", "GOLD"]

    hero_grad = (
        "linear-gradient(120deg, #064e3b 0%, #0f766e 52%, #b45309 100%)"
        if live_auto
        else "linear-gradient(120deg, #0f172a 0%, #1e3a8a 55%, #0e7490 100%)"
    )
    border_glow = "#34d399" if live_auto else "#38bdf8"

    st.markdown(
        f"""
        <style>
        .block-container {{ padding-top: 2.4rem !important; }}
        .hero-banner {{
            background: {hero_grad};
            border: 1px solid {border_glow};
            border-radius: 14px;
            padding: 16px 20px;
            color: #ffffff;
            margin-bottom: 12px;
        }}
        .hero-title {{ font-size: 1.55rem; font-weight: 800; margin: 0; color: #ffffff; }}
        .hero-sub {{ font-size: 0.88rem; opacity: 0.94; margin-top: 4px; color: #f8fafc; }}
        .status-strip {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 14px; }}
        .pill-on-emerald {{
            background: #dcfce7; color: #065f46; border: 1px solid #34d399;
            padding: 4px 12px; border-radius: 999px; font-size: 0.84rem; font-weight: 700;
        }}
        .pill-on-amber {{
            background: #fef3c7; color: #92400e; border: 1px solid #f59e0b;
            padding: 4px 12px; border-radius: 999px; font-size: 0.84rem; font-weight: 700;
        }}
        .pill-off {{
            background: #f1f5f9; color: #334155; border: 1px solid #cbd5e1;
            padding: 4px 11px; border-radius: 999px; font-size: 0.84rem; font-weight: 600;
        }}
        .news-alert-banner {{
            background: linear-gradient(90deg, #7f1d1d 0%, #991b1b 60%, #b45309 100%);
            border: 1px solid #fca5a5;
            border-radius: 10px;
            padding: 12px 16px;
            color: #ffffff;
            font-weight: 700;
            margin-bottom: 12px;
        }}
        </style>
        <div class="hero-banner">
            <div class="hero-title">⚡ Malika Pure Action Price Edge</div>
            <div class="hero-sub">
                Unified Daily Rotation + Top Priorities across Boom & Crash (D1+H4+H1 → M1 Action Px) and Major Forex + GOLD (D1+H4+H1 → H1 Action Px)
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if news_status.get("any_active") and news_status.get("banner_text"):
        st.markdown(
            f'<div class="news-alert-banner">🚨 {news_status["banner_text"]}</div>',
            unsafe_allow_html=True,
        )

    sync_label = st.session_state.get("last_sync_time") or datetime.now().strftime("%H:%M:%S")
    news_detail = (
        f"LOCKED: {', '.join(news_status.get('blocked_currencies', []))}"
        if news_status.get("any_active")
        else f"{st.session_state['cfg_news_pre_min']}m Guard"
    )
    pills_markup = (
        '<div class="status-strip">'
        + pill_html("Auto Mode", bool(live_auto), "Action Px", accent="amber")
        + pill_html("News Guard", bool(live_news_on), news_detail, accent="amber" if news_status.get("any_active") else "emerald")
        + pill_html("FX & GOLD H1", bool(live_fx_auto), "5 Pairs", accent="emerald")
        + pill_html("Top Priorities", bool(live_pick), f"Top {st.session_state['cfg_pick_count']}", accent="amber")
        + pill_html("Unified Schedule", bool(live_rot), datetime.now().strftime("%a"), accent="emerald")
        + pill_html("Pure Action Px", bool(live_htf_on), "Swing + Candles", accent="emerald")
        + pill_html("Action SL/TP", bool(live_h1_sl_tp), f"1:{st.session_state['cfg_h1_tp_rr']:.2f} R:R", accent="emerald")
        + pill_html("Trailing SL", bool(live_trail_sl), f"Start ${st.session_state['cfg_trail_start_usd']:.2f}", accent="amber")
        + f'<span class="pill-off">📌 Top B/C: {", ".join(live_active_syms)}</span>'
        + f'<span class="pill-off">💱 Top FX/GOLD: {", ".join(live_active_fx)}</span>'
        + f'<span class="pill-off">🕒 Synced: {sync_label}</span>'
        + "</div>"
    )
    st.markdown(pills_markup, unsafe_allow_html=True)

    c_sync, c_ref = st.columns([2, 1])
    with c_sync:
        sync_now = st.button("📡 Sync Now (Force Re-Scan & Pick Top Priorities)", use_container_width=True)
    with c_ref:
        refresh_now = st.button("🔄 Refresh Now", use_container_width=True)

    if sync_now or refresh_now:
        try:
            if sync_now:
                push_mode_settings(
                    bridge_url, bridge_secret, st.session_state["cfg_symbols"], req_timeout, force_repick=True
                )
            fetch_status(
                bridge_url,
                bridge_secret,
                st.session_state["cfg_symbols"],
                st.session_state["cfg_use_schedule"],
                req_timeout,
                force_hydrate=True,
            )
        except Exception as exc:
            st.error(f"Sync error: {exc}")

    payload = st.session_state.get("last_payload")
    if not payload or payload.get("status") != "connected":
        st.info(payload.get("mt5_message", "Waiting for MT5 bridge connection...") if payload else "Waiting for bridge...")
        return

    bal = float(payload.get("balance", 0.0))
    eq = float(payload.get("equity", 0.0))
    day_pl = float(payload.get("daily_pl_usd", eq - bal))
    day_lim = float(payload.get("daily_max_loss_usd", 0.0))
    open_trades = payload.get("open_trades") or []
    telem = payload.get("symbol_telemetry") or {}
    sig_logs = list(payload.get("signal_logs") or [])
    ledger = payload.get("trade_ledger") or []

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        st.metric("Balance", f"${bal:,.2f}")
    with m2:
        st.metric("Equity", f"${eq:,.2f}", delta=f"{eq - bal:+.2f}")
    with m3:
        st.metric("Day P/L", f"{day_pl:+.2f}$", delta=f"Limit -${day_lim:.2f}")
    with m4:
        st.metric("Open Positions", len(open_trades))

    # 1. Live Action-Price Signals Table
    st.markdown("### 🎯 Live Action-Price Signals & Pips Targets")
    filter_choice = st.radio(
        "Filter View",
        ["All Markets", "Boom & Crash (M1)", "Forex & GOLD (H1)"],
        horizontal=True,
        key="telem_filter_radio",
    )

    rows = []
    available_syms = []
    for sym, info in telem.items():
        if not isinstance(info, dict):
            continue
        available_syms.append(sym)
        asset_txt = str(info.get("asset_class", ""))
        is_bc = "BOOM" in asset_txt.upper() or "CRASH" in asset_txt.upper() or sym in ALL_BOOM_CRASH
        if filter_choice == "Boom & Crash (M1)" and not is_bc:
            continue
        if filter_choice == "Forex & GOLD (H1)" and is_bc:
            continue

        rows.append(
            {
                "Symbol": sym,
                "Action": info.get("action", "WAIT"),
                "Action Px": info.get("action_price", 0),
                "HTF Bias": info.get("htf_trend_bias", ""),
                "Alignment": info.get("htf_align_status", ""),
                "Pattern": info.get("candle_pattern", ""),
                "Score": info.get("spike_score", 0),
                "TP1": f"{info.get('rec_tp1_price', '-')} (+{info.get('tp1_pips', 0)}p)",
                "TP2": f"{info.get('rec_tp2_price', '-')} (+{info.get('tp2_pips', 0)}p)",
                "TP3": f"{info.get('rec_tp3_price', '-')} (+{info.get('tp3_pips', 0)}p)",
                "SL": f"{info.get('rec_sl_price', '-')} (-{info.get('sl_pips', 0)}p)",
                "Signal": info.get("sig", ""),
            }
        )

    if rows:
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    else:
        st.info("No telemetry rows yet — click Sync Now once MT5 market quotes are active.")

    all_sym_choices = list(dict.fromkeys(available_syms + ALL_ALERT_SYMBOLS))

    # 2. Pips Breakdown Section (Single Button Toggle + Pair/Symbol Selector)
    st.divider()
    pips_btn_label = "📏 Hide Pips Breakdown" if st.session_state["show_pips_section"] else "📏 Show Pips Breakdown (Choose Any Pair / Symbol)"
    if st.button(pips_btn_label, key="toggle_pips_btn"):
        st.session_state["show_pips_section"] = not st.session_state["show_pips_section"]

    if st.session_state["show_pips_section"]:
        pips_idx = all_sym_choices.index(st.session_state["selected_pips_symbol"]) if st.session_state.get("selected_pips_symbol") in all_sym_choices else 0
        chosen_pips_sym = st.selectbox(
            "Choose Pair or Symbol for Pips Breakdown (Entry, SL, TP 1, 2, 3)",
            options=all_sym_choices,
            index=pips_idx,
            key="pips_symbol_dropdown",
        )
        st.session_state["selected_pips_symbol"] = chosen_pips_sym
        p_info = telem.get(chosen_pips_sym) if isinstance(telem.get(chosen_pips_sym), dict) else {}
        if p_info:
            render_pips_breakdown_panel(chosen_pips_sym, p_info)
        else:
            st.info(f"No live telemetry yet for {chosen_pips_sym}. Click Sync Now to fetch quotes.")

    # 3. Multi-Timeframe Support & Resistance Section (Single Button Toggle)
    st.divider()
    sr_btn_label = "📊 Hide Support & Resistance (S1–S3 / R1–R3)" if st.session_state["show_sr_section"] else "📊 Show Support & Resistance (S1–S3 / R1–R3)"
    if st.button(sr_btn_label, key="toggle_sr_btn"):
        st.session_state["show_sr_section"] = not st.session_state["show_sr_section"]

    if st.session_state["show_sr_section"]:
        sr_c_sel, sr_c_tf = st.columns([2, 2])
        sr_idx = all_sym_choices.index(st.session_state["selected_sr_symbol"]) if st.session_state.get("selected_sr_symbol") in all_sym_choices else 0
        with sr_c_sel:
            chosen_sr_sym = st.selectbox("Select Symbol for S/R Levels", options=all_sym_choices, index=sr_idx, key="sr_sym_select")
            st.session_state["selected_sr_symbol"] = chosen_sr_sym
        with sr_c_tf:
            tf_opts = ["Combined MTF", "M1", "H1", "H4", "D1"]
            tf_idx = tf_opts.index(st.session_state["selected_sr_tf"]) if st.session_state.get("selected_sr_tf") in tf_opts else 0
            chosen_sr_tf = st.selectbox("Select Timeframe", options=tf_opts, index=tf_idx, key="sr_tf_select")
            st.session_state["selected_sr_tf"] = chosen_sr_tf

        if chosen_sr_sym in telem and isinstance(telem[chosen_sr_sym], dict):
            render_sr_levels_panel(chosen_sr_sym, telem[chosen_sr_sym], chosen_sr_tf)
        else:
            st.info(f"No S/R data yet for {chosen_sr_sym}. Click Sync Now to fetch quotes.")

    # 4. Single WhatsApp & SMS Pips Alert Section (1 to 1,000+ Phone Numbers, Single Button Toggle)
    st.divider()
    alert_btn_label = "📲 Hide WhatsApp & SMS Pips Alert" if st.session_state["show_alert_section"] else "📲 Open WhatsApp & SMS Pips Alert (1 to 1,000+ Numbers)"
    if st.button(alert_btn_label, key="toggle_alert_btn"):
        st.session_state["show_alert_section"] = not st.session_state["show_alert_section"]

    if st.session_state["show_alert_section"]:
        st.markdown("#### 📲 WhatsApp & SMS Pips Alert Dispatch")
        qa_sym, qa_ch = st.columns([2, 1])
        with qa_sym:
            q_sym = st.selectbox("Alert Symbol / Pair", options=all_sym_choices, index=0, key="q_alert_sym")
        with qa_ch:
            q_ch = st.selectbox("Channel", options=["BOTH", "WHATSAPP", "SMS"], index=0, key="q_alert_ch")

        st.session_state["alert_phones_raw"] = st.text_area(
            "Phone Numbers (1 number or 1,000+ numbers — separate by new line, comma, or space)",
            value=st.session_state["alert_phones_raw"],
            placeholder="+255712345678\n+255713000111, +255714222333",
            height=110,
            key="main_alert_phones_area",
        )
        uploaded_phones_file = st.file_uploader(
            "Optional: Upload .txt or .csv with phone numbers (1 to 1,000+)",
            type=["txt", "csv"],
            key="phones_file_uploader",
        )
        parsed_phones = parse_phone_numbers(st.session_state["alert_phones_raw"], uploaded_phones_file)
        st.caption(f"Parsed recipients: **{len(parsed_phones)}** valid number(s) ready.")

        q_msg = st.text_input(
            "Custom Message (optional — leave blank to send live Entry, SL, TP1, TP2, TP3 & Pips)",
            value="",
            key="q_alert_custom_msg",
        )

        with st.expander("⚙️ Gateway / Webhook Settings (if bridge gateway is not configured)", expanded=False):
            st.session_state["alert_webhook_url"] = st.text_input(
                "Webhook URL (receives JSON {phone_number, symbol, channel, message})",
                value=st.session_state["alert_webhook_url"],
                placeholder="https://your-webhook-endpoint.example.com/alert",
            )
            gw1, gw2 = st.columns(2)
            with gw1:
                st.session_state["alert_wa_token"] = st.text_input(
                    "WhatsApp Cloud API Token (optional)",
                    value=st.session_state["alert_wa_token"],
                    type="password",
                )
            with gw2:
                st.session_state["alert_wa_phone_id"] = st.text_input(
                    "WhatsApp Phone Number ID (optional)",
                    value=st.session_state["alert_wa_phone_id"],
                )

        if st.button("📤 Send Pips Alert to All Recipients", use_container_width=True, key="q_alert_btn"):
            try:
                sym_info = telem.get(q_sym) if isinstance(telem.get(q_sym), dict) else {}
                res_d = dispatch_bulk_pips_alert(
                    bridge_url=bridge_url,
                    bridge_secret=bridge_secret,
                    symbol=q_sym,
                    channel=q_ch,
                    phones=parsed_phones,
                    custom_message=q_msg,
                    telem_info=sym_info,
                    timeout=req_timeout,
                    webhook_url=st.session_state["alert_webhook_url"],
                    wa_token=st.session_state["alert_wa_token"],
                    wa_phone_id=st.session_state["alert_wa_phone_id"],
                )
                render_alert_feedback(res_d)
            except Exception as exc:
                st.error(f"Dispatch error: {exc}")

        if st.session_state.get("last_alert_response") and not st.session_state.get("q_alert_btn"):
            render_alert_feedback(st.session_state["last_alert_response"])

    # 5. Open Positions Section (Single Button Toggle)
    st.divider()
    pos_btn_label = f"📂 Hide Open Positions ({len(open_trades)})" if st.session_state["show_positions_section"] else f"📂 Show Open Positions ({len(open_trades)})"
    if st.button(pos_btn_label, key="toggle_pos_btn"):
        st.session_state["show_positions_section"] = not st.session_state["show_positions_section"]

    if st.session_state["show_positions_section"]:
        if open_trades:
            st.dataframe(pd.DataFrame(open_trades), use_container_width=True, hide_index=True)
            close_col1, close_col2 = st.columns([2, 1])
            tickets = [int(t["Ticket"]) for t in open_trades if "Ticket" in t]
            with close_col1:
                sel_ticket = st.selectbox("Select Ticket to Close", options=tickets, key="close_ticket_sel")
            with close_col2:
                st.write("")
                st.write("")
                if st.button("Close Selected Ticket", use_container_width=True, key="btn_close_selected"):
                    try:
                        r = requests.post(
                            f"{bridge_url.rstrip('/')}/close",
                            json={"secret": bridge_secret, "ticket": int(sel_ticket)},
                            timeout=req_timeout,
                        )
                        st.info(r.json().get("message", "Closed"))
                    except Exception as exc:
                        st.error(f"Close failed: {exc}")
        else:
            st.caption("No open positions.")

    # 6. Signal Log & Closed Trade Ledger Section (Single Button Toggle)
    st.divider()
    log_btn_label = "📜 Hide Signal Log & Closed Trade Ledger" if st.session_state["show_logs_ledger_section"] else "📜 Show Signal Log & Closed Trade Ledger"
    if st.button(log_btn_label, key="toggle_logs_btn"):
        st.session_state["show_logs_ledger_section"] = not st.session_state["show_logs_ledger_section"]

    if st.session_state["show_logs_ledger_section"]:
        log_col, led_col = st.columns(2)
        with log_col:
            st.markdown("#### 📜 Signal & Execution Log")
            if not sig_logs and st.session_state.get("last_alert_response"):
                last_ar = st.session_state["last_alert_response"]
                sig_logs.append(
                    f"[{datetime.now().strftime('%H:%M:%S')}] ALERT {last_ar.get('symbol')} ({last_ar.get('channel')}): "
                    f"{last_ar.get('sent_count', 0)}/{last_ar.get('total_phones', 0)} sent"
                )
            if sig_logs:
                st.text_area("Logs", value="\n".join(sig_logs[:40]), height=240, disabled=True, label_visibility="collapsed")
            else:
                st.caption("No log entries yet.")

        with led_col:
            st.markdown("#### 📒 Closed Trade Ledger")
            if ledger:
                df_led = pd.DataFrame(ledger)
                if st.session_state.get("today_ledger_only") and "Time" in df_led.columns:
                    today_prefix = datetime.now().strftime("%Y-%m-%d")
                    df_today = df_led[df_led["Time"].astype(str).str.startswith(today_prefix)]
                    st.dataframe(df_today if not df_today.empty else df_led.tail(25), use_container_width=True, hide_index=True)
                else:
                    st.dataframe(df_led.tail(35), use_container_width=True, hide_index=True)
            else:
                st.caption("No closed trades logged yet.")


render_live_dashboard()
