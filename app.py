from datetime import datetime, timedelta
from email.message import EmailMessage
import os
import re
import smtplib
import pandas as pd
import requests
import streamlit as st

st.set_page_config(page_title="Malika Action Price Edge", layout="wide")

try:
    from sms_alert import format_edge_alert, send_signal_sms
except ImportError:
    SANDBOX_SMS_URL = "https://api.sandbox.africastalking.com/version1/messaging"
    LIVE_SMS_URL = "https://api.africastalking.com/version1/messaging"

    def _load_dotenv_if_present(env_path: str = ".env") -> None:
        if not os.path.exists(env_path):
            return
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                os.environ.setdefault(key, val)

    def send_signal_sms(
        message: str,
        recipients: list[str],
        username: str | None = None,
        api_key: str | None = None,
        use_sandbox: bool = True,
        sender_id: str | None = None,
    ) -> dict:
        _load_dotenv_if_present()

        resolved_key = (api_key or os.environ.get("AT_API_KEY", "")).strip()
        if not resolved_key:
            raise ValueError("Missing AT_API_KEY environment variable or .env entry.")

        resolved_username = (username or "").strip() or (
            "sandbox" if use_sandbox else os.environ.get("AT_USERNAME", "").strip()
        )
        if not resolved_username:
            raise ValueError("Missing AT_USERNAME for live mode.")

        clean_recipients = [r.strip() for r in (recipients or []) if r and r.strip()]
        if not clean_recipients:
            raise ValueError("No valid SMS recipient phone number provided.")

        url = SANDBOX_SMS_URL if use_sandbox else LIVE_SMS_URL
        headers = {
            "apiKey": resolved_key,
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        payload = {
            "username": resolved_username,
            "to": ",".join(clean_recipients),
            "message": message,
        }
        if sender_id and not use_sandbox:
            payload["from"] = sender_id.strip()

        resp = requests.post(url, headers=headers, data=payload, timeout=15)
        resp.raise_for_status()
        return resp.json()

    def format_edge_alert(
        symbol: str, side: str, entry: str, sl: str, tp: str, note: str = ""
    ) -> str:
        base = (
            f"Malika Action Price Edge ALERT: {side.upper()} {symbol} "
            f"| Entry: {entry} | SL: {sl} | TP: {tp}"
        )
        return f"{base} | {note}" if note else base


BRIDGE_URL_DEFAULT = "http://127.0.0.1:8000"
BRIDGE_SECRET_DEFAULT = "dennis_secret_998877"
DEFAULT_MAKE_WEBHOOK_URL = "https://hook.eu1.make.com/btqfgq3ftenrz9tcom95s4mul9papv0y"

ALL_BOOM_CRASH = [
    "Boom 1000 Index",
    "Boom 900 Index",
    "Boom 600 Index",
    "Boom 500 Index",
    "Boom 300 Index",
    "Boom 150 Index",
    "Boom 50 Index",
    "Crash 1000 Index",
    "Crash 900 Index",
    "Crash 600 Index",
    "Crash 500 Index",
    "Crash 300 Index",
    "Crash 150 Index",
    "Crash 50 Index",
]

MAJOR_FOREX_PAIRS = ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "GOLD"]
ALL_ALERT_SYMBOLS = ALL_BOOM_CRASH + MAJOR_FOREX_PAIRS
CURRENCIES = ["USD", "EUR", "GBP", "JPY", "CHF", "XAU", "GOLD"]
ALERT_CHANNELS = ["ALL_IN_ONE", "WHATSAPP_ONLY", "SMS_ONLY", "TELEGRAM", "EMAIL", "TIKTOK"]

FALLBACK_WEEKLY_SCHEDULE = {
    "Monday": ["Boom 1000 Index", "Crash 1000 Index", "EURUSD", "GBPUSD", "GOLD"],
    "Tuesday": ["Boom 500 Index", "Crash 500 Index", "USDJPY", "USDCHF", "GOLD"],
    "Wednesday": ["Boom 1000 Index", "Crash 500 Index", "EURUSD", "USDJPY", "GOLD"],
    "Thursday": ["Boom 500 Index", "Crash 1000 Index", "GBPUSD", "USDCHF", "GOLD"],
    "Friday": ["Boom 300 Index", "Crash 300 Index", "EURUSD", "GBPUSD", "GOLD"],
    "Saturday": ["Boom 900 Index", "Crash 900 Index", "USDJPY", "USDCHF", "GOLD"],
    "Sunday": ["Boom 600 Index", "Crash 600 Index", "EURUSD", "GBPUSD", "GOLD"],
}


def is_boom_crash_symbol(symbol: str, info: dict | None = None) -> bool:
    s_up = str(symbol or "").strip().upper()
    asset_up = str((info or {}).get("asset_class") or "").upper()
    return (
        symbol in ALL_BOOM_CRASH
        or "BOOM " in s_up
        or "CRASH " in s_up
        or "BOOM" in asset_up
        or "CRASH" in asset_up
    )


def clean_bc_list(syms) -> list[str]:
    if not syms:
        return ["Boom 1000 Index", "Crash 1000 Index"]
    out = [s for s in syms if is_boom_crash_symbol(s)]
    return out if out else ["Boom 1000 Index", "Crash 1000 Index"]


def is_300_index(symbol: str) -> bool:
    s_up = str(symbol or "").upper()
    return (
        ("BOOM 300" in s_up)
        or ("CRASH 300" in s_up)
        or ("BOOM300" in s_up)
        or ("CRASH300" in s_up)
    )


def recommend_lot_size(balance_usd: float, symbol: str, info: dict | None = None) -> tuple[float, str]:
    bal = max(0.0, float(balance_usd or 0.0))
    bc = is_boom_crash_symbol(symbol, info)
    idx300 = is_300_index(symbol)
    is_gold = "GOLD" in str(symbol or "").upper() or "XAU" in str(symbol or "").upper()

    if idx300:
        if bal <= 100:
            return 0.20, "$1–$100 (300 Index Safe)"
        if bal <= 500:
            return 0.20, "$101–$500 (300 Index)"
        if bal <= 2000:
            return 0.30, "$501–$2k (300 Index)"
        if bal <= 10000:
            return 0.50, "$2k–$10k (300 Index)"
        return round(min(2.00, max(0.50, (bal / 10000.0) * 0.50)), 2), "$10k+ (300 Index)"

    if bc:
        if bal <= 100:
            return 0.20, "$1–$100 (B/C Min)"
        if bal <= 500:
            return 0.20, "$101–$500 (B/C)"
        if bal <= 2000:
            return 0.40, "$501–$2k (B/C)"
        if bal <= 10000:
            return 0.80, "$2k–$10k (B/C)"
        return round(min(3.00, max(0.80, (bal / 10000.0) * 0.80)), 2), "$10k+ (B/C)"

    if is_gold:
        if bal <= 100:
            return 0.01, "$1–$100 (GOLD)"
        if bal <= 500:
            return 0.02, "$101–$500 (GOLD)"
        if bal <= 2000:
            return 0.05, "$501–$2k (GOLD)"
        if bal <= 10000:
            return 0.15, "$2k–$10k (GOLD)"
        return round(min(1.00, max(0.15, (bal / 10000.0) * 0.15)), 2), "$10k+ (GOLD)"

    if bal <= 100:
        return 0.01, "$1–$100 (FX)"
    if bal <= 500:
        return 0.03, "$101–$500 (FX)"
    if bal <= 2000:
        return 0.08, "$501–$2k (FX)"
    if bal <= 10000:
        return 0.20, "$2k–$10k (FX)"
    return round(min(1.50, max(0.20, (bal / 10000.0) * 0.20)), 2), "$10k+ (FX)"


def format_sr_table_cells(info: dict) -> tuple[str, str]:
    sr = info.get("sr_levels") or {}
    comb = sr.get("combined") or {}
    sups = comb.get("support") or []
    ress = comb.get("resistance") or []

    s_parts = []
    for i in range(3):
        if i < len(sups):
            s = sups[i]
            s_parts.append(f"S{i+1}:{s.get('price')}[{s.get('strength','Poor')}]")
        else:
            s_parts.append(f"S{i+1}:-[Poor]")

    r_parts = []
    for i in range(3):
        if i < len(ress):
            r = ress[i]
            r_parts.append(f"R{i+1}:{r.get('price')}[{r.get('strength','Poor')}]")
        else:
            r_parts.append(f"R{i+1}:-[Poor]")

    strength_badge = sr.get("sr_strength")
    if not strength_badge:
        s_str = sups[0].get("strength", "Poor") if sups else "Poor"
        r_str = ress[0].get("strength", "Poor") if ress else "Poor"
        strength_badge = f"S:{s_str} / R:{r_str}"

    return strength_badge, f"{' · '.join(s_parts)} | {' · '.join(r_parts)}"


def extract_row_date_str(row: dict) -> str:
    for key in ("time", "timestamp", "date", "close_time", "open_time", "Time"):
        val = row.get(key)
        if not val:
            continue
        s = str(val).strip()
        m = re.search(r"(\d{4}-\d{2}-\d{2})", s)
        if m:
            return m.group(1)
        m2 = re.search(r"(\d{2}/\d{2}/\d{4})", s)
        if m2:
            try:
                return datetime.strptime(m2.group(1), "%d/%m/%Y").strftime("%Y-%m-%d")
            except Exception:
                pass
    return datetime.now().strftime("%Y-%m-%d")


for k, v in {
    "last_payload": None,
    "last_sync_time": None,
    "last_alert_response": None,
    "last_sms_test": None,
    "sms_live_verified": False,
    "auto_order_max_products": 2,
    "use_recommended_lot_for_auto": True,
    "alert_phones_raw": "+255713633111",
    "alert_emails_raw": "",
    "alert_tiktok_targets_raw": "",
    "alert_channel_selected": "ALL_IN_ONE",
    "include_welcome_cta": True,
    "alert_webhook_url": DEFAULT_MAKE_WEBHOOK_URL,
    "reply_dispatch_webhook_url": "",
    "alert_wa_token": "",
    "alert_wa_phone_id": "",
    "wa_gateway_url": "",
    "wa_gateway_token": "",
    "at_use_sandbox": True,
    "at_username": "sandbox",
    "at_api_key": "",
    "at_sender_id": "",
    "auto_sms_alerts_enabled": False,
    "auto_sms_channel": "SMS_ONLY",
    "sent_auto_signal_keys": [],
    "last_auto_sms_status": None,
    "sms_http_url": "",
    "sms_http_method": "POST",
    "sms_http_api_key": "",
    "sms_http_sender_id": "MalikaEdge",
    "tg_bot_token": "",
    "tg_chat_ids_raw": "",
    "admin_notify_chat_id": "",
    "smtp_host": "smtp.gmail.com",
    "smtp_port": 587,
    "smtp_user": "",
    "smtp_pass": "",
    "smtp_from": "",
    "smtp_use_tls": True,
    "tiktok_endpoint_url": "",
    "tiktok_access_token": "",
    "chat_auto_keywords_raw": "ping, test, hello, hi, habari, mambo, signal, signals, yes, interested, start, join, chart, demo",
    "chat_auto_reply_template": (
        "Welcome to Malika Action Price Edge! Thanks for reaching out—we are sharing live Action Price "
        "setups & chart levels. Reply with your question if you need personal guidance."
    ),
    "chat_wait_reply_template": (
        "Welcome to Malika Action Price Edge! Please wait a moment while I check your message "
        "and prepare the exact answer for you."
    ),
    "chat_auto_max_len": 65,
    "chat_threads": [
        {
            "id": "demo_1",
            "customer": "+255712000111",
            "channel": "WHATSAPP",
            "customer_msg": "Interested! How much is VIP and can I test Boom 1000 first?",
            "status": "NEEDS_YOUR_FEED",
            "bot_reply": "Welcome to Malika Action Price Edge! Please wait a moment while I check your message and prepare the exact reply for you.",
            "your_feed": "",
            "updated_at": datetime.now().strftime("%H:%M:%S"),
        }
    ],
    "selected_pips_symbol": "Boom 1000 Index",
    "selected_sr_symbol": "Boom 500 Index",
    "selected_sr_tf": "Combined MTF",
    "show_pips_section": False,
    "show_sr_section": False,
    "show_alert_section": False,
    "show_comm_chat_section": False,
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
    "today_ledger_only": False,
    "telem_filter": "All Markets",
    "telem_actionable_only": False,
    "telem_search": "",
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


def parse_list_items(raw_text: str) -> list[str]:
    if not raw_text:
        return []
    tokens = re.split(r"[\s,;\t\r\n]+", raw_text.strip())
    out: list[str] = []
    seen = set()
    for tok in tokens:
        item = tok.strip()
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def parse_emails(raw_text: str) -> list[str]:
    return [item for item in parse_list_items(raw_text) if "@" in item and "." in item.split("@")[-1]]


def build_default_alert_message(symbol: str, info: dict, include_cta: bool = True, balance_usd: float = 0.0) -> str:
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
    candle_txt = info.get("candle_pattern", "-")
    sw_h = info.get("swing_high", "-")
    sw_l = info.get("swing_low", "-")
    bos_txt = info.get("bos", "NONE")
    _, sr_line = format_sr_table_cells(info or {})
    rec_lot, _ = recommend_lot_size(balance_usd, symbol, info)
    msg = (
        f"⚡ {symbol} | {action}\n"
        f"Entry: {entry_px} | Rec Lot: {rec_lot}\n"
        f"SL: {sl_px} (-{sl_pips} pips)\n"
        f"TP1: {tp1_px} (+{tp1_pips} pips)\n"
        f"TP2: {tp2_px} (+{tp2_pips} pips)\n"
        f"TP3: {tp3_px} (+{tp3_pips} pips)\n"
        f"PA: {candle_txt} | Swings H/L: {sw_h}/{sw_l} ({bos_txt})\n"
        f"S/R: {sr_line}"
    )
    if include_cta:
        msg += (
            "\n\nWelcome to Malika Action Price Edge! Test these signals on your chart. "
            "Interested? Send back your reply right here so we can chat!"
        )
    return msg


def normalize_state_payload(raw: dict) -> dict:
    if not isinstance(raw, dict):
        return {"status": "disconnected"}
    if "status" not in raw:
        raw["status"] = "connected" if raw.get("mt5_connected") else "disconnected"
    if "active_symbols" not in raw:
        raw["active_symbols"] = (
            raw.get("picked_symbols")
            or raw.get("symbols")
            or ["Boom 1000 Index", "Crash 1000 Index"]
        )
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
    if "max_concurrent_symbols" in payload:
        st.session_state["auto_order_max_products"] = max(1, min(5, int(payload["max_concurrent_symbols"])))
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
    max_aligned = max(1, min(5, int(st.session_state.get("auto_order_max_products", 2))))
    use_rec_lot = bool(st.session_state.get("use_recommended_lot_for_auto", True))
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
        "use_recommended_lot": use_rec_lot,
        "trailing_sl_enabled": bool(st.session_state["cfg_trail_sl_on"]),
        "trail_start_dollars": float(st.session_state["cfg_trail_start_usd"]),
        "trail_step_dollars": float(st.session_state["cfg_trail_step_usd"]),
        "max_concurrent_symbols": max_aligned,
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


def send_make_webhook_alert(webhook_url: str, channel: str, target: str, symbol: str, text: str, timeout: int) -> tuple[bool, str]:
    url = (webhook_url or "").strip()
    if not url:
        return False, "Missing Make webhook URL"
    try:
        wr = requests.post(
            url,
            json={
                "symbol": symbol,
                "channel": channel,
                "phone_number": target,
                "recipient": target,
                "message": text,
                "timestamp": datetime.now().isoformat(),
            },
            timeout=timeout,
        )
        if 200 <= wr.status_code < 300:
            return True, f"Sent via Make webhook ({wr.status_code})"
        return False, f"Webhook status {wr.status_code}: {wr.text[:160]}"
    except Exception as exc:
        return False, f"Webhook error: {exc}"


def send_telegram_alert(bot_token: str, chat_id: str, text: str, timeout: int) -> tuple[bool, str]:
    token = (bot_token or "").strip()
    cid = (chat_id or "").strip()
    if not token or not cid:
        return False, "Missing Telegram Bot Token or Chat ID"
    try:
        resp = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": cid, "text": text},
            timeout=timeout,
        )
        data = resp.json() if resp.content else {}
        if resp.status_code == 200 and data.get("ok"):
            return True, f"Telegram sent to {cid}"
        return False, f"Telegram error ({resp.status_code}): {data.get('description') or resp.text[:160]}"
    except Exception as exc:
        return False, f"Telegram exception: {exc}"


def send_whatsapp_gateway_alert(
    wa_url: str, wa_token: str, webhook_fallback_url: str, phone: str, symbol: str, text: str, timeout: int
) -> tuple[bool, str]:
    url = (wa_url or "").strip()
    if url:
        headers = {"Content-Type": "application/json"}
        if (wa_token or "").strip():
            headers["Authorization"] = f"Bearer {wa_token.strip()}"
            headers["x-api-key"] = wa_token.strip()
        try:
            resp = requests.post(
                url,
                json={
                    "channel": "WHATSAPP",
                    "to": phone,
                    "phone_number": phone,
                    "symbol": symbol,
                    "message": text,
                    "timestamp": datetime.now().isoformat(),
                },
                headers=headers,
                timeout=timeout,
            )
            if 200 <= resp.status_code < 300:
                return True, f"WhatsApp gateway ({resp.status_code}) to {phone}"
            return False, f"WhatsApp gateway status {resp.status_code}: {resp.text[:160]}"
        except Exception as exc:
            return False, f"WhatsApp gateway error: {exc}"
    if (webhook_fallback_url or "").strip():
        return send_make_webhook_alert(webhook_fallback_url, "WHATSAPP", phone, symbol, text, timeout)
    return False, "Missing WhatsApp gateway or Make webhook URL"


def send_africastalking_sms_alert(phone: str, text: str) -> tuple[bool, str]:
    use_sandbox = bool(st.session_state.get("at_use_sandbox", True))
    api_key = (st.session_state.get("at_api_key") or "").strip() or None
    username = (st.session_state.get("at_username") or "").strip() or ("sandbox" if use_sandbox else None)
    sender_id = (st.session_state.get("at_sender_id") or "").strip() or None

    try:
        res = send_signal_sms(
            message=text,
            recipients=[phone],
            username=username,
            api_key=api_key,
            use_sandbox=use_sandbox,
            sender_id=sender_id,
        )
        sms_data = (res or {}).get("SMSMessageData") or {}
        recipients = sms_data.get("Recipients") or []
        if not recipients:
            msg_summary = sms_data.get("Message") or "No recipient status returned"
            return False, f"AT {'Sandbox' if use_sandbox else 'Live'} no recipient detail: {msg_summary}"

        first = recipients[0]
        status_str = str(first.get("status", "Unknown")).strip()
        status_lower = status_str.lower()
        code_raw = first.get("statusCode", "")
        msg_id = first.get("messageId", "")
        cost = first.get("cost", "N/A")

        try:
            code_int = int(str(code_raw).strip())
        except Exception:
            code_int = None

        is_accepted = status_lower in {"success", "queued"} and (code_int is None or code_int < 400)
        detail = (
            f"AT {'Sandbox' if use_sandbox else 'Live'} [{status_str}"
            f"{f'/{code_int}' if code_int is not None else ''}] "
            f"cost={cost} id={msg_id or 'none'}"
        )
        return is_accepted, detail
    except Exception as exc:
        return False, f"AT SMS error: {exc}"


def send_sms_http_alert(
    sms_url: str, method: str, api_key: str, sender_id: str, phone: str, symbol: str, text: str, timeout: int
) -> tuple[bool, str]:
    url = (sms_url or "").strip()
    if not url:
        return False, "Missing SMS HTTP Gateway URL"
    headers = {"Content-Type": "application/json"}
    if (api_key or "").strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"
        headers["x-api-key"] = api_key.strip()
    payload = {
        "channel": "SMS",
        "to": phone,
        "phone_number": phone,
        "sender_id": sender_id or "MalikaEdge",
        "symbol": symbol,
        "message": text,
        "timestamp": datetime.now().isoformat(),
    }
    try:
        if (method or "POST").upper() == "GET":
            resp = requests.get(url, params=payload, headers=headers, timeout=timeout)
        else:
            resp = requests.post(url, json=payload, headers=headers, timeout=timeout)
        if 200 <= resp.status_code < 300:
            return True, f"SMS HTTP ({resp.status_code}) to {phone}"
        return False, f"SMS HTTP status {resp.status_code}: {resp.text[:160]}"
    except Exception as exc:
        return False, f"SMS HTTP error: {exc}"


def send_email_alert(
    smtp_host: str,
    smtp_port: int,
    smtp_user: str,
    smtp_pass: str,
    smtp_from: str,
    use_tls: bool,
    to_email: str,
    subject: str,
    body_text: str,
    timeout: int,
) -> tuple[bool, str]:
    host = (smtp_host or "").strip()
    sender = (smtp_from or smtp_user or "").strip()
    if not host or not sender or not to_email:
        return False, "Missing SMTP host, sender, or recipient email"
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = sender
        msg["To"] = to_email
        msg.set_content(body_text)
        with smtplib.SMTP(host, int(smtp_port), timeout=timeout) as server:
            if use_tls:
                server.starttls()
            if (smtp_user or "").strip() and (smtp_pass or "").strip():
                server.login(smtp_user.strip(), smtp_pass)
            server.send_message(msg)
        return True, f"Email sent to {to_email}"
    except Exception as exc:
        return False, f"SMTP error: {exc}"


def send_tiktok_webhook_alert(
    tiktok_url: str, tiktok_token: str, webhook_fallback_url: str, recipient_handle: str, symbol: str, text: str, timeout: int
) -> tuple[bool, str]:
    target_url = (tiktok_url or "").strip() or (webhook_fallback_url or "").strip()
    if not target_url:
        return False, "Missing TikTok endpoint/webhook URL"
    headers = {"Content-Type": "application/json"}
    if (tiktok_token or "").strip():
        headers["Authorization"] = f"Bearer {tiktok_token.strip()}"
    try:
        resp = requests.post(
            target_url,
            json={
                "platform": "tiktok",
                "channel": "TIKTOK",
                "recipient": recipient_handle or "default_audience",
                "symbol": symbol,
                "message": text,
                "timestamp": datetime.now().isoformat(),
            },
            headers=headers,
            timeout=timeout,
        )
        if 200 <= resp.status_code < 300:
            mode_lbl = "TikTok endpoint" if (tiktok_url or "").strip() else "Make webhook (TikTok route)"
            return True, f"Sent via {mode_lbl} ({resp.status_code})"
        return False, f"TikTok route status {resp.status_code}: {resp.text[:160]}"
    except Exception as exc:
        return False, f"TikTok route error: {exc}"


def notify_admin_needs_feed(customer: str, channel: str, customer_msg: str, bot_reply: str, timeout: int):
    summary = (
        f"🚨 MALIKA CHAT NEEDS YOUR FEED\n"
        f"Customer: {customer} ({channel})\n"
        f"They said: {customer_msg}\n"
        f"Wait message sent: {bot_reply}\n"
        f"Action: Open 'Communication & Malika Chat' in app.py and feed your reply."
    )
    admin_tg_id = (st.session_state.get("admin_notify_chat_id") or "").strip()
    tg_token = (st.session_state.get("tg_bot_token") or "").strip()
    if admin_tg_id and tg_token:
        send_telegram_alert(tg_token, admin_tg_id, summary, timeout)


def process_incoming_customer_chat(customer: str, channel: str, customer_msg: str, timeout: int) -> dict:
    txt = (customer_msg or "").strip()
    lower_txt = txt.lower()
    raw_kw = st.session_state.get("chat_auto_keywords_raw", "ping, test, hello, hi, signal, signals, yes, interested")
    instant_triggers = tuple(k.strip().lower() for k in re.split(r"[,;\n]+", raw_kw) if k.strip())
    max_auto_len = int(st.session_state.get("chat_auto_max_len", 65))
    has_question_mark = "?" in txt
    needs_human = has_question_mark or (not any(w in lower_txt for w in instant_triggers)) or len(txt) > max_auto_len

    if needs_human:
        bot_reply = st.session_state.get(
            "chat_wait_reply_template",
            "Welcome to Malika Action Price Edge! Please wait a moment while I check your message and get the exact reply ready for you.",
        )
        status = "NEEDS_YOUR_FEED"
    else:
        bot_reply = st.session_state.get(
            "chat_auto_reply_template",
            "Welcome to Malika Action Price Edge! Thanks for replying—we are sending test signals and details.",
        )
        status = "AUTO_ANSWERED"

    reply_url = (st.session_state.get("reply_dispatch_webhook_url") or st.session_state.get("alert_webhook_url") or "").strip()
    if reply_url:
        send_make_webhook_alert(reply_url, f"{channel}_CHAT_REPLY", customer, "MALIKA_CHAT", bot_reply, timeout)

    if needs_human:
        notify_admin_needs_feed(customer, channel, txt, bot_reply, timeout)

    thread_item = {
        "id": f"chat_{int(datetime.now().timestamp() * 1000)}",
        "customer": customer,
        "channel": channel,
        "customer_msg": txt,
        "status": status,
        "bot_reply": bot_reply,
        "your_feed": "",
        "updated_at": datetime.now().strftime("%H:%M:%S"),
    }
    st.session_state["chat_threads"].insert(0, thread_item)
    return thread_item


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
    emails: list[str] | None = None,
    tiktok_targets: list[str] | None = None,
    include_cta: bool = True,
    balance_usd: float = 0.0,
) -> dict:
    emails = emails or []
    tiktok_targets = tiktok_targets or []
    tg_chat_ids = parse_list_items(st.session_state.get("tg_chat_ids_raw", ""))

    msg_text = (custom_message or "").strip() or build_default_alert_message(
        symbol, telem_info or {}, include_cta=include_cta, balance_usd=balance_usd
    )
    if (custom_message or "").strip() and include_cta and "Malika Action Price Edge" not in msg_text:
        msg_text += "\n\nWelcome to Malika Action Price Edge! Test these signals & send back your reply."

    per_phone_results = []
    sent_count = 0
    failed_count = 0
    bridge_gateway_missing = False

    def record_target(recipient_label: str, ch_name: str, ok: bool, detail: str):
        nonlocal sent_count, failed_count
        if ok:
            sent_count += 1
        else:
            failed_count += 1
        per_phone_results.append({"phone": recipient_label, "channel": ch_name, "ok": ok, "detail": detail})

    if channel in ("WHATSAPP_ONLY", "ALL_IN_ONE", "BOTH", "WHATSAPP") and phones:
        for phone in phones:
            ok, detail = send_whatsapp_gateway_alert(
                wa_url=st.session_state.get("wa_gateway_url", ""),
                wa_token=st.session_state.get("wa_gateway_token", "") or wa_token,
                webhook_fallback_url=webhook_url,
                phone=phone,
                symbol=symbol,
                text=msg_text,
                timeout=timeout,
            )
            record_target(phone, "WHATSAPP", ok, detail)

    if channel in ("SMS_ONLY", "ALL_IN_ONE", "BOTH", "SMS") and phones:
        for phone in phones:
            one_ok, one_detail = send_africastalking_sms_alert(phone=phone, text=msg_text)

            if not one_ok and st.session_state.get("sms_http_url", "").strip():
                http_ok, http_detail = send_sms_http_alert(
                    sms_url=st.session_state.get("sms_http_url", ""),
                    method=st.session_state.get("sms_http_method", "POST"),
                    api_key=st.session_state.get("sms_http_api_key", ""),
                    sender_id=st.session_state.get("sms_http_sender_id", "MalikaEdge"),
                    phone=phone,
                    symbol=symbol,
                    text=msg_text,
                    timeout=timeout,
                )
                if http_ok:
                    one_ok, one_detail = True, http_detail
                else:
                    one_detail = f"{one_detail} | {http_detail}"

            if not one_ok:
                try:
                    r = requests.post(
                        f"{bridge_url.rstrip('/')}/send_pips_alert",
                        json={
                            "secret": bridge_secret,
                            "symbol": symbol,
                            "channel": "SMS",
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
                        br_err = data.get("error") or str(data.get("results") or "Bridge rejected")
                        if "not configured" in br_err.lower():
                            bridge_gateway_missing = True
                        one_detail = f"{one_detail} | Bridge: {br_err}"
                except Exception as exc:
                    one_detail = f"{one_detail} | Bridge error: {exc}"

            if not one_ok and webhook_url.strip():
                wh_ok, wh_detail = send_make_webhook_alert(webhook_url, "SMS", phone, symbol, msg_text, timeout)
                if wh_ok:
                    one_ok, one_detail = True, wh_detail
                else:
                    one_detail = f"{one_detail} | {wh_detail}"

            record_target(phone, "SMS", one_ok, one_detail)

    if channel in ("TELEGRAM", "ALL_IN_ONE") and tg_chat_ids:
        for cid in tg_chat_ids:
            ok, detail = send_telegram_alert(st.session_state.get("tg_bot_token", ""), cid, msg_text, timeout)
            if not ok and webhook_url.strip():
                ok, detail = send_make_webhook_alert(webhook_url, "TELEGRAM", cid, symbol, msg_text, timeout)
            record_target(cid, "TELEGRAM", ok, detail)

    if channel in ("EMAIL", "ALL_IN_ONE") and emails:
        subject = f"Malika Action Price Edge Alert: {symbol}"
        for addr in emails:
            ok, detail = send_email_alert(
                smtp_host=st.session_state.get("smtp_host", ""),
                smtp_port=int(st.session_state.get("smtp_port", 587)),
                smtp_user=st.session_state.get("smtp_user", ""),
                smtp_pass=st.session_state.get("smtp_pass", ""),
                smtp_from=st.session_state.get("smtp_from", ""),
                use_tls=bool(st.session_state.get("smtp_use_tls", True)),
                to_email=addr,
                subject=subject,
                body_text=msg_text,
                timeout=timeout,
            )
            if not ok and webhook_url.strip():
                ok, detail = send_make_webhook_alert(webhook_url, "EMAIL", addr, symbol, msg_text, timeout)
            record_target(addr, "EMAIL", ok, detail)

    if channel in ("TIKTOK", "ALL_IN_ONE") and (tiktok_targets or st.session_state.get("tiktok_endpoint_url") or webhook_url.strip()):
        tt_list = tiktok_targets or ["tiktok_audience"]
        for handle in tt_list:
            ok, detail = send_tiktok_webhook_alert(
                tiktok_url=st.session_state.get("tiktok_endpoint_url", ""),
                tiktok_token=st.session_state.get("tiktok_access_token", ""),
                webhook_fallback_url=webhook_url,
                recipient_handle=handle,
                symbol=symbol,
                text=msg_text,
                timeout=timeout,
            )
            record_target(handle, "TIKTOK", ok, detail)

    total_attempts = sent_count + failed_count
    if total_attempts == 0:
        res_err = {
            "ok": False,
            "error": "Add at least 1 recipient (phone, email, Telegram chat ID, or TikTok/Make webhook) before sending.",
            "symbol": symbol,
            "channel": channel,
            "total_phones": 0,
            "sent_count": 0,
            "failed_count": 0,
            "results": [],
        }
        st.session_state["last_alert_response"] = res_err
        return res_err

    summary_err = ""
    if failed_count > 0:
        detail_bits = [f"{r['phone']} ({r['channel']}): {r['detail']}" for r in per_phone_results if not r["ok"]]
        if bridge_gateway_missing and not webhook_url.strip():
            summary_err = f"Sent {sent_count}/{total_attempts} — {failed_count} failed. " + " | ".join(detail_bits[:3])
        else:
            summary_err = f"Sent {sent_count}/{total_attempts} ({failed_count} failed) — " + " | ".join(detail_bits[:3])

    res_out = {
        "ok": sent_count > 0 and failed_count == 0,
        "partial": sent_count > 0 and failed_count > 0,
        "error": summary_err,
        "symbol": symbol,
        "channel": channel,
        "total_phones": total_attempts,
        "sent_count": sent_count,
        "failed_count": failed_count,
        "message": msg_text,
        "results": per_phone_results,
    }
    st.session_state["last_alert_response"] = res_out
    return res_out


def maybe_send_automatic_signal_sms(telem: dict, bridge_url: str, bridge_secret: str, timeout: int, balance_usd: float = 0.0):
    if not st.session_state.get("auto_sms_alerts_enabled"):
        return
    if not isinstance(telem, dict) or not telem:
        return

    use_sandbox = bool(st.session_state.get("at_use_sandbox", True))
    ch = st.session_state.get("auto_sms_channel", "SMS_ONLY")
    if not use_sandbox and ch in ("SMS_ONLY", "ALL_IN_ONE") and not st.session_state.get("sms_live_verified", False):
        st.session_state["last_auto_sms_status"] = {
            "time": datetime.now().strftime("%H:%M:%S"),
            "symbol": "GATE",
            "action": "PAUSED",
            "ok": False,
            "summary": "Live test not verified yet — run 'Send Test SMS Now' after recharge",
        }
        return

    phones = parse_phone_numbers(st.session_state.get("alert_phones_raw", ""))
    if not phones:
        return

    seen_keys = set(st.session_state.get("sent_auto_signal_keys") or [])
    new_keys = []

    for sym, info in telem.items():
        if not isinstance(info, dict):
            continue
        action = str(info.get("action") or "WAIT").upper()
        if action not in ("BUY", "SELL"):
            continue

        entry_px = info.get("action_price", info.get("rec_entry", ""))
        sl_px = info.get("rec_sl_price", "")
        tp1_px = info.get("rec_tp1_price", "")
        sig_key = f"{sym}|{action}|{entry_px}|{sl_px}|{tp1_px}"
        if sig_key in seen_keys:
            continue

        res = dispatch_bulk_pips_alert(
            bridge_url=bridge_url,
            bridge_secret=bridge_secret,
            symbol=sym,
            channel=ch,
            phones=phones,
            custom_message="",
            telem_info=info,
            timeout=timeout,
            webhook_url=st.session_state.get("alert_webhook_url", ""),
            wa_token=st.session_state.get("alert_wa_token", ""),
            wa_phone_id=st.session_state.get("alert_wa_phone_id", ""),
            include_cta=bool(st.session_state.get("include_welcome_cta", True)),
            balance_usd=balance_usd,
        )
        seen_keys.add(sig_key)
        new_keys.append(sig_key)
        st.session_state["last_auto_sms_status"] = {
            "time": datetime.now().strftime("%H:%M:%S"),
            "symbol": sym,
            "action": action,
            "ok": bool(res.get("ok") or res.get("partial")),
            "summary": f"{res.get('sent_count', 0)}/{res.get('total_phones', 0)} sent",
        }

    if new_keys:
        st.session_state["sent_auto_signal_keys"] = list(seen_keys)[-200:]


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


def render_pips_breakdown_panel(symbol: str, info: dict, balance_usd: float = 0.0):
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
    rec_lot, tier_lbl = recommend_lot_size(balance_usd, symbol, info)
    sr_badge, sr_detail = format_sr_table_cells(info)

    candle_txt = info.get("candle_pattern", "-")
    sw_h = info.get("swing_high", "-")
    sw_l = info.get("swing_low", "-")
    bos_txt = info.get("bos", "NONE")
    sl_usd = info.get("rec_sl_usd", 0.0)
    tp_usd = info.get("rec_tp_usd", 0.0)

    st.markdown(
        f"#### 📏 Pips Breakdown & Price Action — {symbol} ({action}) · **Rec Lot: `{rec_lot}`** ({tier_lbl}) · **{sr_badge}**"
    )
    st.caption(
        f"Candle/Shape: **{candle_txt}** | Swings High/Low: **{sw_h} / {sw_l}** ({bos_txt}) | "
        f"Est Risk/Reward: **-${sl_usd:.2f} / +${tp_usd:.2f}** | Levels: {sr_detail}"
    )
    p1, p2, p3, p4, p5, p6 = st.columns(6)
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
    with p6:
        st.metric("Rec Lot", f"{rec_lot}", delta=tier_lbl)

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

    htf_sw = info.get("htf_swings") or {}
    if htf_sw:
        st.markdown("**Multi-Timeframe Swing Highs / Lows & BOS**")
        sw_rows = [
            {
                "Timeframe": tf_k,
                "Swing High": v.get("high", "-"),
                "Swing Low": v.get("low", "-"),
                "Break of Structure": v.get("bos", "NONE"),
            }
            for tf_k, v in htf_sw.items()
            if isinstance(v, dict)
        ]
        if sw_rows:
            st.dataframe(pd.DataFrame(sw_rows), use_container_width=True, hide_index=True)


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
                    "Strength": r.get("strength", "Poor"),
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
                    "Strength": s.get("strength", "Poor"),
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
        req_timeout = st.slider("Timeout (sec)", min_value=5, max_value=45, value=5)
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

    st.markdown("**Command Max Aligned Pairs (Capital Cap)**")
    cur_cap_cmd = int(st.session_state.get("auto_order_max_products", 2))
    cmd_cols = st.columns(5)
    for idx_n, n_val in enumerate([1, 2, 3, 4, 5]):
        with cmd_cols[idx_n]:
            btn_type = "primary" if cur_cap_cmd == n_val else "secondary"
            if st.button(f"{n_val}", key=f"cmd_pairs_btn_{n_val}", type=btn_type, use_container_width=True):
                st.session_state["auto_order_max_products"] = n_val
                try:
                    push_mode_settings(bridge_url, bridge_secret, st.session_state["cfg_symbols"], req_timeout)
                    fetch_status(
                        bridge_url,
                        bridge_secret,
                        st.session_state["cfg_symbols"],
                        st.session_state["cfg_use_schedule"],
                        req_timeout,
                        force_hydrate=True,
                    )
                    st.toast(f"Auto Execution set to {n_val} pair(s)")
                except Exception as exc:
                    st.error(f"Failed to set {n_val} pair(s): {exc}")

    if st.session_state["cfg_auto_mode"]:
        st.session_state["use_recommended_lot_for_auto"] = st.checkbox(
            "Use Capital-Recommended Lot (incl. 300 Index)",
            value=bool(st.session_state.get("use_recommended_lot_for_auto", True)),
        )

    with st.popover("📲 Africa's Talking SMS & Auto Alerts", use_container_width=True):
        prev_sb = bool(st.session_state["at_use_sandbox"])
        new_sb = st.toggle("Use AT Sandbox (Simulator)", value=prev_sb)
        if new_sb != prev_sb:
            st.session_state["at_use_sandbox"] = new_sb
            st.session_state["sms_live_verified"] = False

        prev_user = st.session_state["at_username"]
        new_user = st.text_input(
            "AT Username",
            value="sandbox" if st.session_state["at_use_sandbox"] else prev_user,
            disabled=bool(st.session_state["at_use_sandbox"]),
        )
        if not st.session_state["at_use_sandbox"] and new_user != prev_user:
            st.session_state["at_username"] = new_user
            st.session_state["sms_live_verified"] = False

        prev_key = st.session_state["at_api_key"]
        new_key = st.text_input(
            "AT API Key (or leave blank to load from .env / AT_API_KEY)",
            value=prev_key,
            type="password",
        )
        if new_key != prev_key:
            st.session_state["at_api_key"] = new_key
            st.session_state["sms_live_verified"] = False

        if not st.session_state["at_use_sandbox"]:
            prev_sid = st.session_state["at_sender_id"]
            new_sid = st.text_input(
                "Live Sender ID / Shortcode (optional)",
                value=prev_sid,
            )
            if new_sid != prev_sid:
                st.session_state["at_sender_id"] = new_sid
                st.session_state["sms_live_verified"] = False

        st.session_state["alert_phones_raw"] = st.text_area(
            "SMS / Alert Recipients (1 or many, comma/newline separated)",
            value=st.session_state["alert_phones_raw"],
            height=75,
            key="sidebar_at_phones",
        )
        st.session_state["auto_sms_alerts_enabled"] = st.toggle(
            "Auto-Send SMS on New BUY/SELL Signals",
            value=bool(st.session_state["auto_sms_alerts_enabled"]),
        )
        st.session_state["auto_sms_channel"] = st.selectbox(
            "Auto Alert Channel",
            options=["SMS_ONLY", "ALL_IN_ONE"],
            index=0 if st.session_state["auto_sms_channel"] == "SMS_ONLY" else 1,
        )
        if st.button("🧪 Send Test SMS Now", use_container_width=True):
            test_phones = parse_phone_numbers(st.session_state["alert_phones_raw"])
            if not test_phones:
                st.session_state["last_sms_test"] = {
                    "ok": False,
                    "summary": "0/0 accepted",
                    "detail": "Enter at least one valid phone number first.",
                }
            else:
                cur_bal = float((st.session_state.get("last_payload") or {}).get("balance") or 0.0)
                res_test = dispatch_bulk_pips_alert(
                    bridge_url=bridge_url,
                    bridge_secret=bridge_secret,
                    symbol="Boom 1000 Index",
                    channel="SMS_ONLY",
                    phones=test_phones,
                    custom_message=format_edge_alert(
                        "Boom 1000 Index", "BUY", "14250.00", "14210.00", "14330.00", "Test SMS"
                    ),
                    telem_info={},
                    timeout=req_timeout,
                    webhook_url=st.session_state["alert_webhook_url"],
                    include_cta=False,
                    balance_usd=cur_bal,
                )
                details_str = " | ".join(
                    f"{r['phone']}: {r['detail']}" for r in (res_test.get("results") or [])
                ) or (res_test.get("error") or "Test SMS failed")
                test_record = {
                    "ok": bool(res_test.get("ok")),
                    "summary": f"{res_test.get('sent_count', 0)}/{res_test.get('total_phones', 0)} accepted",
                    "detail": details_str,
                }
                st.session_state["last_sms_test"] = test_record
                if res_test.get("ok") and not st.session_state["at_use_sandbox"]:
                    st.session_state["sms_live_verified"] = True

        latest_sms_test = st.session_state.get("last_sms_test")
        if latest_sms_test:
            if latest_sms_test["ok"]:
                st.success(f"{latest_sms_test['summary']} — {latest_sms_test['detail']}")
            else:
                st.error(f"{latest_sms_test['summary']} — {latest_sms_test['detail']}")

    latest_sms_test_sidebar = st.session_state.get("last_sms_test")
    if latest_sms_test_sidebar:
        if latest_sms_test_sidebar["ok"]:
            st.caption(f"✅ Last SMS Test: {latest_sms_test_sidebar['summary']} ({latest_sms_test_sidebar['detail']})")
        else:
            st.caption(f"⚠️ Last SMS Test: {latest_sms_test_sidebar['summary']} ({latest_sms_test_sidebar['detail']})")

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
                    bridge_url,
                    bridge_secret,
                    st.session_state["cfg_symbols"],
                    st.session_state["cfg_use_schedule"],
                    req_timeout,
                    force_hydrate=True,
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
                "Manual B/C Pairs (Deriv Boom & Crash)",
                options=ALL_BOOM_CRASH,
                default=[s for s in clean_bc_list(st.session_state["cfg_symbols"]) if s in ALL_BOOM_CRASH],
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
                st.success("Schedule & priorities updated")
            except Exception as exc:
                st.error(f"Update failed: {exc}")

    with st.popover("🧠 Price Action Rules & SL/TP", use_container_width=True):
        st.session_state["cfg_htf_trend_on"] = st.toggle(
            "Require HTF Structure Alignment", value=bool(st.session_state["cfg_htf_trend_on"])
        )
        st.session_state["cfg_htf_confirm_h4_d1"] = st.toggle(
            "Confirm H1 with H4 / D1 Trend", value=bool(st.session_state["cfg_htf_confirm_h4_d1"])
        )
        st.session_state["cfg_m1_pullback_filter"] = st.toggle(
            "M1 Pullback / Structure Filter", value=bool(st.session_state["cfg_m1_pullback_filter"])
        )
        st.session_state["cfg_min_spike_score"] = st.slider(
            "Min Boom/Crash PA Score", 45, 95, int(st.session_state["cfg_min_spike_score"])
        )
        st.session_state["cfg_min_fx_score"] = st.slider(
            "Min Forex/GOLD PA Score", 45, 95, int(st.session_state["cfg_min_fx_score"])
        )
        st.session_state["cfg_h1_sl_mult"] = st.number_input(
            "SL ATR Multiplier", min_value=0.3, max_value=5.0, value=float(st.session_state["cfg_h1_sl_mult"]), step=0.1
        )
        st.session_state["cfg_h1_tp_rr"] = st.number_input(
            "TP Risk:Reward Ratio", min_value=1.0, max_value=6.0, value=float(st.session_state["cfg_h1_tp_rr"]), step=0.25
        )
        st.session_state["cfg_trail_sl_on"] = st.toggle(
            "Trailing Profit Lock SL", value=bool(st.session_state["cfg_trail_sl_on"])
        )
        if st.button("Sync Price Action Rules", use_container_width=True):
            try:
                push_mode_settings(bridge_url, bridge_secret, st.session_state["cfg_symbols"], req_timeout)
                st.success("Price Action rules synced to bridge")
            except Exception as exc:
                st.error(f"Sync failed: {exc}")

    with st.popover("🎯 Manual Order / Close All", use_container_width=True):
        manual_choices = ALL_ALERT_SYMBOLS
        order_sym = st.selectbox("Pair (Boom/Crash M1 or Major FX / GOLD H1)", options=manual_choices, index=0)
        cur_bal_m = float((st.session_state.get("last_payload") or {}).get("balance") or 0.0)
        rec_lot_m, rec_tier_m = recommend_lot_size(cur_bal_m, order_sym)
        st.caption(f"Recommended Lot for {order_sym}: **{rec_lot_m}** ({rec_tier_m})")
        default_side_idx = 0 if "BOOM" in order_sym.upper() else (1 if "CRASH" in order_sym.upper() else 0)
        order_side = st.radio("Side", ["BUY", "SELL"], index=default_side_idx, horizontal=True)
        default_lot_val = (
            rec_lot_m
            if cur_bal_m > 0
            else (
                float(st.session_state["cfg_fx_lot"])
                if order_sym in MAJOR_FOREX_PAIRS
                else float(st.session_state["cfg_lot"])
            )
        )
        order_lot = st.number_input("Lot", min_value=0.01, max_value=10.0, value=float(default_lot_val), step=0.01)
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
                resp_j = r.json()
                if resp_j.get("status") == "success":
                    st.success(resp_j.get("message", "Submitted"))
                else:
                    st.error(resp_j.get("message", "Order failed"))
            except Exception as exc:
                st.error(f"Order error: {exc}")
        if st.button("🛑 Close All Bot Trades", use_container_width=True):
            try:
                r = requests.post(
                    f"{bridge_url.rstrip('/')}/close_all", json={"secret": bridge_secret}, timeout=req_timeout
                )
                st.warning(r.json().get("message", "Close all submitted"))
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

    payload = st.session_state.get("last_payload") or {}
    live_auto = payload.get("auto_mode", st.session_state["cfg_auto_mode"])
    live_fx_auto = payload.get("forex_auto_enabled", st.session_state["cfg_fx_auto"])
    live_pick = payload.get("auto_pick_enabled", st.session_state["cfg_auto_pick"])
    live_rot = payload.get("use_daily_schedule", st.session_state["cfg_use_schedule"])
    live_news_on = payload.get("news_guard_enabled", st.session_state["cfg_news_on"])
    news_status = payload.get("news_status") or {}
    live_htf_on = payload.get("htf_trend_enabled", st.session_state["cfg_htf_trend_on"])
    live_h1_sl_tp = payload.get("h1_sl_tp_enabled", st.session_state["cfg_h1_sl_tp_on"])
    live_trail_sl = payload.get("trailing_sl_enabled", st.session_state["cfg_trail_sl_on"])
    live_active_syms = payload.get("active_symbols") or st.session_state["cfg_symbols"]
    live_active_fx = payload.get("active_fx_symbols") or ["EURUSD", "GBPUSD", "GOLD"]
    active_max_pairs = int(payload.get("max_concurrent_symbols", st.session_state.get("auto_order_max_products", 2)))

    hero_grad = (
        "linear-gradient(120deg, #064e3b 0%, #0f766e 52%, #b45309 100%)"
        if live_auto
        else "linear-gradient(120deg, #0f172a 0%, #1e3a8a 55%, #0e7490 100%)"
    )
    border_glow = "#34d399" if live_auto else "#38bdf8"

    st.markdown(
        f"""
        <style>
        .block-container {{ padding-top: 2.0rem !important; }}
        .hero-banner {{
            background: {hero_grad};
            border: 1px solid {border_glow};
            border-radius: 16px;
            padding: 18px 22px;
            color: #ffffff;
            margin-bottom: 12px;
            box-shadow: 0 6px 18px rgba(15, 23, 42, 0.14);
        }}
        .hero-title {{
            font-size: 2.05rem;
            font-weight: 900;
            line-height: 1.15;
            letter-spacing: -0.01em;
            margin: 0;
            color: #ffffff;
        }}
        .hero-sub {{
            font-size: 0.92rem;
            opacity: 0.95;
            margin-top: 6px;
            color: #f8fafc;
        }}
        .status-strip {{ display: flex; flex-wrap: wrap; gap: 7px; margin-bottom: 12px; }}
        .pill-on-emerald {{
            background: #dcfce7; color: #065f46; border: 1px solid #34d399;
            padding: 4px 11px; border-radius: 999px; font-size: 0.82rem; font-weight: 700;
        }}
        .pill-on-amber {{
            background: #fef3c7; color: #92400e; border: 1px solid #f59e0b;
            padding: 4px 11px; border-radius: 999px; font-size: 0.82rem; font-weight: 700;
        }}
        .pill-off {{
            background: #f1f5f9; color: #334155; border: 1px solid #cbd5e1;
            padding: 4px 10px; border-radius: 999px; font-size: 0.82rem; font-weight: 600;
        }}
        .news-alert-banner {{
            background: linear-gradient(90deg, #7f1d1d 0%, #991b1b 60%, #b45309 100%);
            border: 1px solid #fca5a5;
            border-radius: 10px;
            padding: 10px 14px;
            color: #ffffff;
            font-weight: 700;
            margin-bottom: 10px;
        }}
        .tool-slot {{
            margin-top: 8px;
            margin-bottom: 8px;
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

    for warn in (payload.get("exit_warnings") or [])[-2:]:
        if isinstance(warn, dict) and warn.get("message"):
            st.warning(f"⚠️ {warn['message']}")

    sync_label = st.session_state.get("last_sync_time") or datetime.now().strftime("%H:%M:%S")
    news_detail = (
        f"LOCKED: {', '.join(news_status.get('blocked_currencies', []))}"
        if news_status.get("any_active")
        else f"{st.session_state['cfg_news_pre_min']}m Guard"
    )
    algo_ok = bool(payload.get("algo_trading_allowed", True))
    pills_markup = (
        '<div class="status-strip">'
        + pill_html("Auto Mode", bool(live_auto), f"Max {active_max_pairs} Pair(s)", accent="amber")
        + pill_html("MT5 Algo", algo_ok, "Ready" if algo_ok else "Enable in MT5", accent="emerald")
        + pill_html("News Guard", bool(live_news_on), news_detail, accent="amber")
        + pill_html("FX + GOLD H1", bool(live_fx_auto), "5 Pairs", accent="emerald")
        + pill_html("Auto-Pick", bool(live_pick), st.session_state["cfg_pick_cadence"], accent="emerald")
        + pill_html("Rotation", bool(live_rot), payload.get("schedule_day") or datetime.now().strftime("%A"), accent="emerald")
        + pill_html("HTF Trend", bool(live_htf_on), st.session_state["cfg_htf_primary"], accent="emerald")
        + pill_html("SL/TP", bool(live_h1_sl_tp), f"1:{st.session_state['cfg_h1_tp_rr']}", accent="emerald")
        + pill_html("Trail SL", bool(live_trail_sl), f"+${st.session_state['cfg_trail_start_usd']:.2f}", accent="emerald")
        + f'<span class="pill-off">🕒 Synced {sync_label}</span>'
        + "</div>"
    )
    st.markdown(pills_markup, unsafe_allow_html=True)

    c1, c2, c3, c4 = st.columns(4)
    balance_val = float(payload.get("balance") or 0.0)
    equity_val = float(payload.get("equity") or 0.0)
    day_pl_val = float(payload.get("daily_pl_usd") or 0.0)
    day_max_loss = float(payload.get("daily_max_loss_usd") or 0.0)
    open_trades = payload.get("open_trades") or []
    telem = payload.get("symbol_telemetry") or {}

    if isinstance(telem, dict) and telem:
        maybe_send_automatic_signal_sms(telem, bridge_url, bridge_secret, req_timeout, balance_usd=balance_val)

    with c1:
        st.metric(
            "MT5 Status",
            "CONNECTED" if payload.get("status") == "connected" else "DISCONNECTED",
            delta="Ready" if algo_ok else "Algo Disabled in MT5",
        )
    with c2:
        st.metric("Balance", f"${balance_val:,.2f}", delta=f"Today: {day_pl_val:+.2f}$ / -${day_max_loss:.2f}")
    with c3:
        st.metric("Equity", f"${equity_val:,.2f}", delta=f"{equity_val - balance_val:+.2f}")
    with c4:
        st.metric("Open Positions", len(open_trades))

    st.caption(
        f"🎯 **Top Boom/Crash Priorities:** {', '.join(clean_bc_list(live_active_syms))}  |  "
        f"💱 **Top Forex/GOLD Priorities:** {', '.join(live_active_fx)}  |  "
        f"⚡ **Auto Order Cap:** {active_max_pairs} aligned pair(s)"
    )

    if isinstance(telem, dict) and telem:
        telem_keys = list(telem.keys())

        if st.session_state["selected_pips_symbol"] not in telem_keys:
            st.session_state["selected_pips_symbol"] = (
                "Boom 1000 Index" if "Boom 1000 Index" in telem_keys else telem_keys[0]
            )
        if st.session_state["selected_sr_symbol"] not in telem_keys:
            st.session_state["selected_sr_symbol"] = (
                "Boom 500 Index" if "Boom 500 Index" in telem_keys else telem_keys[0]
            )

        st.markdown("### 📡 Live Market Telemetry & Action Signals")
        f_col1, f_col2, f_col3 = st.columns([2, 1.5, 2.5])
        with f_col1:
            st.session_state["telem_filter"] = st.radio(
                "Market View",
                options=["All Markets", "Boom & Crash (M1)", "Major Forex & GOLD (H1)"],
                index=["All Markets", "Boom & Crash (M1)", "Major Forex & GOLD (H1)"].index(
                    st.session_state["telem_filter"]
                ),
                horizontal=True,
                label_visibility="collapsed",
            )
        with f_col2:
            st.session_state["telem_actionable_only"] = st.toggle(
                "⚡ Actionable Only (BUY/SELL)",
                value=bool(st.session_state.get("telem_actionable_only", False)),
            )
        with f_col3:
            st.session_state["telem_search"] = st.text_input(
                "Search Symbol / Pattern",
                value=st.session_state.get("telem_search", ""),
                placeholder="Filter by symbol, Engulfing, BOS, Marubozu...",
                label_visibility="collapsed",
            )

        rows = []
        active_set = set(clean_bc_list(live_active_syms)) | set(live_active_fx)
        search_q = (st.session_state.get("telem_search") or "").strip().lower()
        actionable_only = bool(st.session_state.get("telem_actionable_only", False))

        for sym, info in telem.items():
            if not isinstance(info, dict):
                continue
            is_bc = is_boom_crash_symbol(sym, info)
            if st.session_state["telem_filter"] == "Boom & Crash (M1)" and not is_bc:
                continue
            if st.session_state["telem_filter"] == "Major Forex & GOLD (H1)" and is_bc:
                continue

            action_val = str(info.get("action") or "WAIT").upper()
            if actionable_only and action_val not in ("BUY", "SELL"):
                continue

            candle_val = info.get("candle_pattern", "-")
            bos_val = info.get("bos", "NONE")
            align_val = info.get("htf_align_status", "-")
            if search_q:
                haystack = f"{sym} {action_val} {candle_val} {bos_val} {align_val}".lower()
                if search_q not in haystack:
                    continue

            sr_badge, sr_line = format_sr_table_cells(info)
            rec_lot_val, _ = recommend_lot_size(balance_val, sym, info)
            rows.append(
                {
                    "Priority": "⭐" if sym in active_set else "",
                    "Symbol": sym,
                    "TF": info.get("entry_tf", "M1" if is_bc else "H1"),
                    "Action": action_val,
                    "Score": int(info.get("spike_score", 0)),
                    "Candle & Shape": candle_val,
                    "Swing High": info.get("swing_high", "-"),
                    "Swing Low": info.get("swing_low", "-"),
                    "BOS": bos_val,
                    "HTF Bias": info.get("htf_trend_bias", "-"),
                    "Alignment": align_val,
                    "Rec Lot": rec_lot_val,
                    "Entry Px": info.get("action_price", info.get("rec_entry", "-")),
                    "SL": f"{info.get('rec_sl_price', '-')} (-{info.get('sl_pips', 0)}p)",
                    "TP 1": f"{info.get('rec_tp1_price', '-')} (+{info.get('tp1_pips', 0)}p)",
                    "TP 2": f"{info.get('rec_tp2_price', '-')} (+{info.get('tp2_pips', 0)}p)",
                    "S/R Strength": sr_badge,
                    "S/R Levels": sr_line,
                    "Confidence": info.get("confidence", "-"),
                }
            )

        if rows:
            df_telem = pd.DataFrame(rows)
            df_telem["_act_rank"] = df_telem["Action"].map(lambda a: 0 if a in ("BUY", "SELL") else 1)
            df_telem = df_telem.sort_values(by=["_act_rank", "Score"], ascending=[True, False]).drop(columns=["_act_rank"])
            st.dataframe(df_telem, use_container_width=True, hide_index=True)
        else:
            st.info("No instruments match the active filter.")

        st.markdown('<div class="tool-slot">', unsafe_allow_html=True)
        if st.button("📏 Pips Breakdown & Swing Structure", use_container_width=True):
            st.session_state["show_pips_section"] = not st.session_state["show_pips_section"]
        if st.session_state["show_pips_section"]:
            with st.container(border=True):
                sel_pips_sym = st.selectbox(
                    "Instrument for Pips Breakdown",
                    options=telem_keys,
                    index=telem_keys.index(st.session_state["selected_pips_symbol"]),
                    key="pips_breakdown_selector",
                )
                st.session_state["selected_pips_symbol"] = sel_pips_sym
                render_pips_breakdown_panel(sel_pips_sym, telem.get(sel_pips_sym) or {}, balance_usd=balance_val)
        st.markdown("</div>", unsafe_allow_html=True)

        st.markdown('<div class="tool-slot">', unsafe_allow_html=True)
        if st.button("📊 Support & Resistance Lines (MTF)", use_container_width=True):
            st.session_state["show_sr_section"] = not st.session_state["show_sr_section"]
        if st.session_state["show_sr_section"]:
            with st.container(border=True):
                sr_sel_c1, sr_sel_c2 = st.columns([2, 2])
                with sr_sel_c1:
                    sel_sr_sym = st.selectbox(
                        "Instrument for S/R Lines",
                        options=telem_keys,
                        index=telem_keys.index(st.session_state["selected_sr_symbol"]),
                        key="sr_lines_symbol_selector",
                    )
                    st.session_state["selected_sr_symbol"] = sel_sr_sym
                with sr_sel_c2:
                    tf_choices = ["Combined MTF", "M1", "H1", "H4", "D1"]
                    sel_sr_tf = st.selectbox(
                        "Timeframe View",
                        options=tf_choices,
                        index=tf_choices.index(st.session_state["selected_sr_tf"]),
                        key="sr_lines_tf_selector",
                    )
                    st.session_state["selected_sr_tf"] = sel_sr_tf
                render_sr_levels_panel(sel_sr_sym, telem.get(sel_sr_sym) or {}, sel_sr_tf)
        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="tool-slot">', unsafe_allow_html=True)
    if st.button("📣 Send Signals (WhatsApp, SMS, Telegram, Email & TikTok)", use_container_width=True):
        st.session_state["show_alert_section"] = not st.session_state["show_alert_section"]
    if st.session_state["show_alert_section"]:
        with st.container(border=True):
            alert_sym_options = list(dict.fromkeys(list(telem.keys()) + ALL_ALERT_SYMBOLS))
            default_alert_sym = (
                st.session_state["selected_pips_symbol"]
                if st.session_state["selected_pips_symbol"] in alert_sym_options
                else alert_sym_options[0]
            )
            a_col1, a_col2 = st.columns([2, 2])
            with a_col1:
                alert_sym = st.selectbox(
                    "Signal Instrument",
                    options=alert_sym_options,
                    index=alert_sym_options.index(default_alert_sym),
                    key="pips_alert_symbol_box",
                )
            with a_col2:
                alert_ch = st.selectbox(
                    "Delivery Channel",
                    options=ALERT_CHANNELS,
                    index=ALERT_CHANNELS.index(st.session_state["alert_channel_selected"]),
                    key="pips_alert_channel_box",
                )
                st.session_state["alert_channel_selected"] = alert_ch

            p_col1, p_col2 = st.columns([3, 2])
            with p_col1:
                st.session_state["alert_phones_raw"] = st.text_area(
                    "Phone Numbers (WhatsApp & SMS — comma, space, or newline separated)",
                    value=st.session_state["alert_phones_raw"],
                    height=85,
                    placeholder="+255713633111, +254700000002",
                    key="bulk_phones_textarea",
                )
            with p_col2:
                uploaded_phones_file = st.file_uploader(
                    "Or Upload Contacts (.txt / .csv)",
                    type=["txt", "csv"],
                    key="bulk_phones_file",
                )
                st.session_state["include_welcome_cta"] = st.checkbox(
                    "Include Welcome & Reply Invitation",
                    value=bool(st.session_state.get("include_welcome_cta", True)),
                )

            m_col1, m_col2 = st.columns([3, 2])
            with m_col1:
                st.session_state["alert_emails_raw"] = st.text_input(
                    "Email Recipients (comma/space separated)",
                    value=st.session_state["alert_emails_raw"],
                    placeholder="trader1@example.com, vip@example.com",
                )
            with m_col2:
                st.session_state["alert_tiktok_targets_raw"] = st.text_input(
                    "TikTok Handles / Targets (optional)",
                    value=st.session_state["alert_tiktok_targets_raw"],
                    placeholder="@malika_vip, @trader_handle",
                )

            parsed_phones = parse_phone_numbers(st.session_state["alert_phones_raw"], uploaded_phones_file)
            parsed_emails = parse_emails(st.session_state["alert_emails_raw"])
            parsed_tiktoks = parse_list_items(st.session_state["alert_tiktok_targets_raw"])
            parsed_tg = parse_list_items(st.session_state.get("tg_chat_ids_raw", ""))

            st.caption(
                f"📋 Ready Targets → **Phones:** {len(parsed_phones)} | **Telegram IDs:** {len(parsed_tg)} | "
                f"**Emails:** {len(parsed_emails)} | **TikTok:** {len(parsed_tiktoks)}"
            )

            with st.expander("⚙️ Channel Connectors (Africa's Talking SMS, WhatsApp, Telegram, Email & TikTok)", expanded=False):
                st.markdown("**1. Africa's Talking SMS (Primary SMS Engine)**")
                at_c1, at_c2, at_c3 = st.columns([1.2, 1.4, 2.4])
                with at_c1:
                    sb_now = st.toggle(
                        "Sandbox Mode",
                        value=bool(st.session_state["at_use_sandbox"]),
                        key="exp_at_sandbox",
                    )
                    if sb_now != bool(st.session_state["at_use_sandbox"]):
                        st.session_state["at_use_sandbox"] = sb_now
                        st.session_state["sms_live_verified"] = False
                with at_c2:
                    u_now = st.text_input(
                        "AT Username",
                        value="sandbox" if st.session_state["at_use_sandbox"] else st.session_state["at_username"],
                        disabled=bool(st.session_state["at_use_sandbox"]),
                        key="exp_at_user",
                    )
                    if not st.session_state["at_use_sandbox"] and u_now != st.session_state["at_username"]:
                        st.session_state["at_username"] = u_now
                        st.session_state["sms_live_verified"] = False
                with at_c3:
                    k_now = st.text_input(
                        "AT API Key (or .env AT_API_KEY)",
                        value=st.session_state["at_api_key"],
                        type="password",
                        key="exp_at_key",
                    )
                    if k_now != st.session_state["at_api_key"]:
                        st.session_state["at_api_key"] = k_now
                        st.session_state["sms_live_verified"] = False

                st.divider()
                st.markdown("**2. Make / Custom Webhook (WhatsApp & Multi-Channel Router)**")
                st.session_state["alert_webhook_url"] = st.text_input(
                    "Webhook URL (Pre-filled with your Make Webhook)",
                    value=st.session_state["alert_webhook_url"],
                )
                wa_c1, wa_c2 = st.columns(2)
                with wa_c1:
                    st.session_state["wa_gateway_url"] = st.text_input(
                        "Direct WhatsApp Gateway URL (optional)",
                        value=st.session_state["wa_gateway_url"],
                    )
                with wa_c2:
                    st.session_state["wa_gateway_token"] = st.text_input(
                        "Direct WhatsApp Bearer Token (optional)",
                        value=st.session_state["wa_gateway_token"],
                        type="password",
                    )

                st.divider()
                st.markdown("**3. Optional HTTP SMS Fallback**")
                s_c1, s_c2, s_c3 = st.columns([3, 1, 2])
                with s_c1:
                    st.session_state["sms_http_url"] = st.text_input(
                        "Custom SMS HTTP Gateway URL (optional)",
                        value=st.session_state["sms_http_url"],
                    )
                with s_c2:
                    st.session_state["sms_http_method"] = st.selectbox(
                        "Method",
                        options=["POST", "GET"],
                        index=0 if st.session_state["sms_http_method"] == "POST" else 1,
                    )
                with s_c3:
                    st.session_state["sms_http_api_key"] = st.text_input(
                        "Custom SMS API Key / Token",
                        value=st.session_state["sms_http_api_key"],
                        type="password",
                    )

                st.divider()
                st.markdown("**4. Telegram Bot API**")
                tg_c1, tg_c2 = st.columns(2)
                with tg_c1:
                    st.session_state["tg_bot_token"] = st.text_input(
                        "Telegram Bot Token",
                        value=st.session_state["tg_bot_token"],
                        type="password",
                    )
                with tg_c2:
                    st.session_state["tg_chat_ids_raw"] = st.text_input(
                        "Telegram Chat IDs (comma separated)",
                        value=st.session_state["tg_chat_ids_raw"],
                    )

                st.divider()
                st.markdown("**5. Email (SMTP)**")
                em_c1, em_c2, em_c3 = st.columns([2, 1, 2])
                with em_c1:
                    st.session_state["smtp_host"] = st.text_input("SMTP Host", value=st.session_state["smtp_host"])
                with em_c2:
                    st.session_state["smtp_port"] = st.number_input(
                        "SMTP Port", min_value=1, max_value=65535, value=int(st.session_state["smtp_port"])
                    )
                with em_c3:
                    st.session_state["smtp_user"] = st.text_input("SMTP Username", value=st.session_state["smtp_user"])
                em_c4, em_c5 = st.columns(2)
                with em_c4:
                    st.session_state["smtp_pass"] = st.text_input(
                        "SMTP Password / App Password", value=st.session_state["smtp_pass"], type="password"
                    )
                with em_c5:
                    st.session_state["smtp_from"] = st.text_input("From Email", value=st.session_state["smtp_from"])

                st.divider()
                st.markdown("**6. TikTok Route**")
                tt_c1, tt_c2 = st.columns(2)
                with tt_c1:
                    st.session_state["tiktok_endpoint_url"] = st.text_input(
                        "TikTok Webhook / Bridge URL (optional)",
                        value=st.session_state["tiktok_endpoint_url"],
                    )
                with tt_c2:
                    st.session_state["tiktok_access_token"] = st.text_input(
                        "TikTok Access Token (optional)",
                        value=st.session_state["tiktok_access_token"],
                        type="password",
                    )

            custom_pips_msg = st.text_area(
                "Custom Message Override (optional — leave blank to auto-format Entry, SL, TP1–3, Swings, S/R & Welcome CTA)",
                value="",
                height=70,
                key="pips_alert_custom_msg",
            )

            if st.button("🚀 Send Signal Now", type="primary", use_container_width=True):
                dispatch_bulk_pips_alert(
                    bridge_url=bridge_url,
                    bridge_secret=bridge_secret,
                    symbol=alert_sym,
                    channel=alert_ch,
                    phones=parsed_phones,
                    custom_message=custom_pips_msg,
                    telem_info=telem.get(alert_sym) or {},
                    timeout=req_timeout,
                    webhook_url=st.session_state["alert_webhook_url"],
                    wa_token=st.session_state["alert_wa_token"],
                    wa_phone_id=st.session_state["alert_wa_phone_id"],
                    emails=parsed_emails,
                    tiktok_targets=parsed_tiktoks,
                    include_cta=bool(st.session_state.get("include_welcome_cta", True)),
                    balance_usd=balance_val,
                )

            render_alert_feedback(st.session_state.get("last_alert_response"))
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="tool-slot">', unsafe_allow_html=True)
    pending_count = sum(1 for t in st.session_state["chat_threads"] if t.get("status") == "NEEDS_YOUR_FEED")
    chat_btn_label = f"💬 Communication & Malika Chat ({pending_count} waiting for your feed)"
    if st.button(chat_btn_label, use_container_width=True):
        st.session_state["show_comm_chat_section"] = not st.session_state["show_comm_chat_section"]
    if st.session_state["show_comm_chat_section"]:
        with st.container(border=True):
            st.markdown("#### 💬 Malika Communication & Chat Machine")
            with st.expander("⚙️ Editable Auto-Reply Keywords & Templates", expanded=False):
                st.session_state["chat_auto_keywords_raw"] = st.text_area(
                    "Instant Auto-Reply Keywords (comma-separated — messages matching these get an instant reply without '?' )",
                    value=st.session_state["chat_auto_keywords_raw"],
                    height=65,
                )
                st.session_state["chat_auto_max_len"] = st.slider(
                    "Max Message Length for Auto-Reply (longer messages escalate to you)",
                    min_value=25,
                    max_value=200,
                    value=int(st.session_state["chat_auto_max_len"]),
                )
                st.session_state["chat_auto_reply_template"] = st.text_area(
                    "Instant Auto-Reply Template",
                    value=st.session_state["chat_auto_reply_template"],
                    height=65,
                )
                st.session_state["chat_wait_reply_template"] = st.text_area(
                    "Human-Escalation Wait Reply Template",
                    value=st.session_state["chat_wait_reply_template"],
                    height=65,
                )

            cfg_c1, cfg_c2 = st.columns(2)
            with cfg_c1:
                st.session_state["reply_dispatch_webhook_url"] = st.text_input(
                    "Outbound Reply Webhook URL (optional — defaults to Make Webhook)",
                    value=st.session_state["reply_dispatch_webhook_url"],
                )
            with cfg_c2:
                st.session_state["admin_notify_chat_id"] = st.text_input(
                    "Your Admin Telegram Chat ID (notifies you when a customer needs your feed)",
                    value=st.session_state["admin_notify_chat_id"],
                )

            st.divider()
            st.markdown("**Log / Simulate Incoming Customer Reply**")
            in_c1, in_c2, in_c3 = st.columns([2, 1.3, 3.7])
            with in_c1:
                in_customer = st.text_input("Customer Contact / Handle", value="+255712000111", key="chat_in_cust")
            with in_c2:
                in_channel = st.selectbox(
                    "Channel", ["WHATSAPP", "SMS", "TELEGRAM", "EMAIL", "TIKTOK"], key="chat_in_ch"
                )
            with in_c3:
                in_msg = st.text_input(
                    "Customer Message",
                    placeholder="e.g., 'Interested! Send signals' or 'How much is VIP?'",
                    key="chat_in_msg",
                )
            if st.button("📩 Process Customer Message", use_container_width=True):
                if in_msg.strip():
                    item = process_incoming_customer_chat(
                        in_customer.strip(), in_channel, in_msg.strip(), req_timeout
                    )
                    if item["status"] == "NEEDS_YOUR_FEED":
                        st.warning(
                            f"Sent polite wait message to {item['customer']} and queued thread for YOUR feed."
                        )
                    else:
                        st.success(f"Auto-replied to {item['customer']}: {item['bot_reply']}")
                else:
                    st.warning("Type the customer's message first.")

            st.divider()
            st.markdown("**Customer Inbox & Your Human Feed**")
            for idx, thread in enumerate(st.session_state["chat_threads"]):
                badge = "🟠 NEEDS YOUR FEED" if thread["status"] == "NEEDS_YOUR_FEED" else "✅ ANSWERED"
                with st.container(border=True):
                    st.markdown(
                        f"**{badge}** · `{thread['customer']}` via **{thread['channel']}** · _{thread['updated_at']}_"
                    )
                    st.write(f"**Customer:** {thread['customer_msg']}")
                    st.caption(f"**Auto/Wait Message Sent:** {thread['bot_reply']}")

                    feed_key = f"feed_input_{thread['id']}_{idx}"
                    typed_feed = st.text_input(
                        "Feed Your Exact Reply to Send Back to Customer",
                        value=thread.get("your_feed", ""),
                        placeholder="Type your exact answer here and click Send Your Feed...",
                        key=feed_key,
                    )
                    if st.button("📤 Send Your Feed to Customer", key=f"send_feed_btn_{thread['id']}_{idx}"):
                        if typed_feed.strip():
                            reply_url = (
                                st.session_state.get("reply_dispatch_webhook_url")
                                or st.session_state.get("alert_webhook_url")
                                or ""
                            ).strip()
                            sent_ok = True
                            detail_msg = "Recorded in chat inbox"
                            if thread["channel"] == "TELEGRAM" and st.session_state.get("tg_bot_token"):
                                sent_ok, detail_msg = send_telegram_alert(
                                    st.session_state["tg_bot_token"],
                                    thread["customer"],
                                    typed_feed.strip(),
                                    req_timeout,
                                )
                            elif thread["channel"] == "EMAIL" and "@" in thread["customer"]:
                                sent_ok, detail_msg = send_email_alert(
                                    st.session_state.get("smtp_host", ""),
                                    int(st.session_state.get("smtp_port", 587)),
                                    st.session_state.get("smtp_user", ""),
                                    st.session_state.get("smtp_pass", ""),
                                    st.session_state.get("smtp_from", ""),
                                    bool(st.session_state.get("smtp_use_tls", True)),
                                    thread["customer"],
                                    "Malika Action Price Edge Reply",
                                    typed_feed.strip(),
                                    req_timeout,
                                )
                            elif reply_url:
                                sent_ok, detail_msg = send_make_webhook_alert(
                                    reply_url,
                                    f"{thread['channel']}_HUMAN_FEED",
                                    thread["customer"],
                                    "MALIKA_CHAT",
                                    typed_feed.strip(),
                                    req_timeout,
                                )

                            st.session_state["chat_threads"][idx]["your_feed"] = typed_feed.strip()
                            st.session_state["chat_threads"][idx]["bot_reply"] = typed_feed.strip()
                            st.session_state["chat_threads"][idx]["status"] = "ANSWERED_BY_YOU"
                            st.session_state["chat_threads"][idx]["updated_at"] = datetime.now().strftime("%H:%M:%S")
                            if sent_ok:
                                st.success(f"Your reply was sent ({detail_msg}).")
                            else:
                                st.warning(f"Saved reply, gateway notice: {detail_msg}")
                        else:
                            st.warning("Enter your reply text before sending.")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="tool-slot">', unsafe_allow_html=True)
    if st.button(f"📌 Open Positions ({len(open_trades)})", use_container_width=True):
        st.session_state["show_positions_section"] = not st.session_state["show_positions_section"]
    if st.session_state["show_positions_section"]:
        with st.container(border=True):
            if open_trades:
                st.dataframe(pd.DataFrame(open_trades), use_container_width=True, hide_index=True)
                tkt_options = [int(t["Ticket"]) for t in open_trades if "Ticket" in t]
                if tkt_options:
                    cl_c1, cl_c2 = st.columns([2, 1])
                    with cl_c1:
                        sel_tkt = st.selectbox(
                            "Select Ticket to Close",
                            options=tkt_options,
                            format_func=lambda tk: next(
                                (
                                    f"#{tk} — {r.get('Symbol')} {r.get('Type')} ({r.get('P/L ($)', 0):+.2f}$)"
                                    for r in open_trades
                                    if int(r.get("Ticket", -1)) == tk
                                ),
                                str(tk),
                            ),
                        )
                    with cl_c2:
                        if st.button("Close Selected Ticket", use_container_width=True):
                            try:
                                r = requests.post(
                                    f"{bridge_url.rstrip('/')}/close",
                                    json={"secret": bridge_secret, "ticket": int(sel_tkt)},
                                    timeout=req_timeout,
                                )
                                res_c = r.json()
                                if res_c.get("status") == "success":
                                    st.success(res_c.get("message", "Closed"))
                                else:
                                    st.error(res_c.get("message", "Close failed"))
                            except Exception as exc:
                                st.error(f"Close error: {exc}")
            else:
                st.caption("No open positions.")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="tool-slot">', unsafe_allow_html=True)
    if st.button("📜 Execution Logs & Closed Trade Ledger", use_container_width=True):
        st.session_state["show_logs_ledger_section"] = not st.session_state["show_logs_ledger_section"]
    if st.session_state["show_logs_ledger_section"]:
        with st.container(border=True):
            l1, l2 = st.columns([1.3, 1.7])
            with l1:
                st.markdown("**Execution Logs**")
                logs = payload.get("signal_logs") or []
                if logs:
                    for line in logs[:20]:
                        st.text(line)
                else:
                    st.caption("Waiting for live action price events...")
            with l2:
                hdr_c1, hdr_c2 = st.columns([2, 1.5])
                with hdr_c1:
                    st.markdown("**Closed Trade Ledger**")
                with hdr_c2:
                    st.session_state["today_ledger_only"] = st.toggle(
                        "Today's Trades Only",
                        value=bool(st.session_state.get("today_ledger_only", False)),
                    )

                ledger = payload.get("trade_ledger") or []
                today_iso = datetime.now().strftime("%Y-%m-%d")
                if st.session_state["today_ledger_only"]:
                    filtered_ledger = [r for r in ledger if extract_row_date_str(r) == today_iso]
                else:
                    filtered_ledger = ledger

                if filtered_ledger:
                    df_l = pd.DataFrame(filtered_ledger)
                    if "Profit_USD" in df_l.columns:
                        pnl_series = pd.to_numeric(df_l["Profit_USD"], errors="coerce").fillna(0.0)
                        total_pnl = float(pnl_series.sum())
                        wins_cnt = int((pnl_series > 0).sum())
                        losses_cnt = int((pnl_series < 0).sum())
                        m_a, m_b, m_c = st.columns(3)
                        with m_a:
                            st.metric("Shown Trades", len(df_l))
                        with m_b:
                            st.metric("Net P/L ($)", f"{total_pnl:+.2f}")
                        with m_c:
                            st.metric("Wins / Losses", f"{wins_cnt}W / {losses_cnt}L")
                    st.dataframe(df_l.iloc[::-1], use_container_width=True, hide_index=True)
                else:
                    if st.session_state["today_ledger_only"]:
                        st.caption(f"No closed trades recorded yet for today ({today_iso}).")
                    else:
                        st.caption("No closed trades recorded yet.")
    st.markdown("</div>", unsafe_allow_html=True)


render_live_dashboard()
