from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import json
import os
import re
import smtplib
import urllib.request
import numpy as np
import pandas as pd
import requests
import streamlit as st

st.set_page_config(
    page_title="Malika Price Action Age",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
        .block-container {
            padding-top: 1.25rem;
            padding-bottom: 2rem;
        }
        [data-testid="stToolbar"] {
            visibility: hidden;
            height: 0px;
        }
        .stDeployButton {
            display: none;
        }
        [data-testid="collapsedControl"],
        [data-testid="stSidebarCollapseButton"],
        button[kind="headerNoPadding"] {
            visibility: visible !important;
            opacity: 1 !important;
            display: flex !important;
        }
        [data-testid="stSidebar"][aria-expanded="false"] {
            min-width: 0px !important;
            margin-left: 0px !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

_ARROW_PLACEHOLDERS = {"-", "—", "–", "N/A", "NA", "NONE", "NULL", "NAN", ""}


def make_arrow_safe(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return df
    out = df.copy()
    for col in out.columns:
        if out[col].dtype == object or str(out[col].dtype).startswith("string"):
            raw_str = out[col].where(out[col].notna(), None).astype("string").str.strip()
            upper_str = raw_str.str.upper()
            is_placeholder = raw_str.isna() | upper_str.isin(_ARROW_PLACEHOLDERS)
            non_placeholder = raw_str[~is_placeholder]

            if non_placeholder.empty:
                out[col] = raw_str.fillna("").astype(str)
                continue

            numeric_candidate = pd.to_numeric(non_placeholder, errors="coerce")
            if numeric_candidate.notna().all():
                out[col] = np.nan
                out.loc[non_placeholder.index, col] = numeric_candidate.to_numpy(dtype=float)
                out[col] = pd.to_numeric(out[col], errors="coerce")
            else:
                out[col] = raw_str.fillna("-").astype(str)
    return out


def render_safe_dataframe(df: pd.DataFrame, *, editor: bool = False, **kwargs):
    safe_df = make_arrow_safe(df)
    if "use_container_width" in kwargs:
        use_wide = kwargs.pop("use_container_width")
        kwargs.setdefault("width", "stretch" if use_wide else "content")
    kwargs.setdefault("width", "stretch")
    if editor:
        return st.data_editor(safe_df, **kwargs)
    return st.dataframe(safe_df, **kwargs)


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
SMS_SERVICE_URL = os.environ.get("SMS_SERVICE_URL", "http://127.0.0.1:8001").rstrip("/")
DEFAULT_MAKE_WEBHOOK_URL = "https://hook.eu1.make.com/btqfgq3ftenrz9tcom95s4mul9papv0y"

BROKER_OPTIONS = ["DERIV", "EXNESS", "HEADWAY", "CUSTOM"]
BROKER_DEFAULT_SERVERS = {
    "DERIV": {"DEMO": "Deriv-Demo", "LIVE": "Deriv-Server"},
    "EXNESS": {"DEMO": "Exness-MT5Trial", "LIVE": "Exness-MT5Real"},
    "HEADWAY": {"DEMO": "Headway-Demo", "LIVE": "Headway-Live"},
    "CUSTOM": {"DEMO": "", "LIVE": ""},
}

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

MAJOR_FOREX_PAIRS = [
    "EURUSD",
    "GBPUSD",
    "USDJPY",
    "USDCHF",
    "AUDUSD",
    "USDCAD",
    "NZDUSD",
    "EURJPY",
    "GBPJPY",
    "GOLD",
]
ALL_ALERT_SYMBOLS = ALL_BOOM_CRASH + MAJOR_FOREX_PAIRS
CURRENCIES = ["USD", "EUR", "GBP", "JPY", "CHF", "AUD", "CAD", "NZD", "XAU", "GOLD"]
ALERT_CHANNELS = ["ALL_IN_ONE", "WHATSAPP_ONLY", "SMS_ONLY", "TELEGRAM", "EMAIL", "TIKTOK"]
ACTIONABLE_OR_HOLD = {"BUY", "SELL", "HOLD BUY", "HOLD SELL"}
BLOCKED_ENTRY_QUALITIES = {"MISSING_PX", "INVALID_PX", "HIGH_SPREAD", "COUNTER_BOS", "TIGHT_SR", "GUARDED"}

FALLBACK_WEEKLY_SCHEDULE = {
    "Monday": ["Boom 1000 Index", "Crash 1000 Index", "EURUSD", "GBPUSD", "GOLD"],
    "Tuesday": ["Boom 500 Index", "Crash 500 Index", "USDJPY", "USDCHF", "GOLD"],
    "Wednesday": ["Boom 1000 Index", "Crash 500 Index", "EURUSD", "USDJPY", "GOLD"],
    "Thursday": ["Boom 500 Index", "Crash 1000 Index", "GBPUSD", "USDCHF", "GOLD"],
    "Friday": ["Boom 300 Index", "Crash 300 Index", "EURUSD", "GBPUSD", "GOLD"],
    "Saturday": ["Boom 900 Index", "Crash 900 Index", "USDJPY", "USDCHF", "GOLD"],
    "Sunday": ["Boom 600 Index", "Crash 600 Index", "EURUSD", "GBPUSD", "GOLD"],
}


def get_market_status(now_utc: datetime | None = None) -> dict:
    now = now_utc or datetime.now(timezone.utc)
    weekday = now.weekday()
    forex_closed = (
        weekday == 5
        or (weekday == 4 and now.hour >= 22)
        or (weekday == 6 and now.hour < 22)
    )
    return {
        "forex_closed": forex_closed,
        "badge_text": "Weekend Synthetic Active" if forex_closed else "FX & Synthetics Open",
        "forex_label": (
            "Major Forex & GOLD (H1) — Weekend Closed"
            if forex_closed
            else "Major Forex & GOLD (H1)"
        ),
    }


def _safe_float(val: object) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(str(val).strip())
        return num if num == num and abs(num) != float("inf") else None
    except Exception:
        return None


def normalize_confidence_str(raw_conf: object, fallback_score: int = 0) -> str:
    if isinstance(raw_conf, str) and "/" in raw_conf:
        left, right = raw_conf.split("/", 1)
        num = _safe_float(re.sub(r"[^0-9.\-]", "", left))
        den = _safe_float(re.sub(r"[^0-9.\-]", "", right))
        if num is not None and den is not None and den > 0:
            clamped_num = max(0.0, min(num, den))
            return f"{int(round(clamped_num))}/{int(round(den))}"
    num_only = _safe_float(raw_conf)
    if num_only is not None:
        cap = max(100.0, float(fallback_score or 0))
        return f"{int(round(max(0.0, min(num_only, cap))))}/{int(round(cap))}"
    return "-"


def evaluate_price_action_entry(info: dict, action_val: str) -> tuple[str, str]:
    info = info or {}
    action = str(action_val or "").upper().strip()
    is_buy = action in ("BUY", "HOLD BUY")
    is_sell = action in ("SELL", "HOLD SELL")
    if not (is_buy or is_sell):
        return "NO_SIDE", "No directional bias"

    entry = _safe_float(info.get("action_price", info.get("rec_entry")))
    sl = _safe_float(info.get("rec_sl_price"))
    tp1 = _safe_float(info.get("rec_tp1_price"))
    if entry is None or sl is None or tp1 is None:
        return "MISSING_PX", "Incomplete entry/SL/TP1"

    risk = abs(entry - sl)
    reward = abs(tp1 - entry)
    if risk <= 0 or reward <= 0:
        return "INVALID_PX", "Zero risk or reward distance"

    if is_buy and not (sl < entry < tp1):
        return "INVALID_PX", "BUY levels inverted vs SL/TP1"
    if is_sell and not (tp1 < entry < sl):
        return "INVALID_PX", "SELL levels inverted vs SL/TP1"

    spread = _safe_float(info.get("spread_price", info.get("spread")))
    if spread is not None and spread > risk * 0.25:
        return "HIGH_SPREAD", f"Spread {spread:.4g} > 25% of SL risk"

    bos = str(info.get("bos") or "NONE").upper()
    pa_check_raw = str(info.get("pa_check") or "").strip()
    pa_check = pa_check_raw.upper()
    aligned_bos = (
        (is_buy and "BULL BOS" in bos and "BEAR" not in bos)
        or (is_sell and "BEAR BOS" in bos and "BULL" not in bos)
    )
    opposed_bos = (
        (is_buy and "BEAR BOS" in bos)
        or (is_sell and "BULL BOS" in bos)
    )
    if opposed_bos and "SWEEP" not in pa_check:
        return "COUNTER_BOS", f"Opposing structure ({bos})"

    sr = info.get("sr_levels") or {}
    comb = sr.get("combined") or {}
    sups = [s for s in (comb.get("support") or []) if isinstance(s, dict)]
    ress = [r for r in (comb.get("resistance") or []) if isinstance(r, dict)]

    obstacle_price = None
    obstacle_strength = ""
    if is_buy and ress:
        obstacle_price = _safe_float(ress[0].get("price"))
        obstacle_strength = str(ress[0].get("strength") or "").upper()
    elif is_sell and sups:
        obstacle_price = _safe_float(sups[0].get("price"))
        obstacle_strength = str(sups[0].get("strength") or "").upper()

    room_ok = True
    room_note = "Clear room"
    if obstacle_price is not None:
        dist = (obstacle_price - entry) if is_buy else (entry - obstacle_price)
        min_room = risk * (1.0 if obstacle_strength in ("STRONG", "MAJOR", "HIGH") else 0.85)
        if 0 < dist < min_room:
            room_ok = False
            room_note = f"Obstacle {dist:.4g} ahead (<{min_room/risk:.2f}x SL)"

    candle = str(info.get("candle_pattern") or "").upper()
    buy_candle_ok = (
        any(k in candle for k in ("BULL", "HAMMER", "PIN", "MORNING", "INSIDE"))
        and "BEAR" not in candle
    )
    sell_candle_ok = (
        any(k in candle for k in ("BEAR", "SHOOTING", "HANGING", "EVENING", "INSIDE"))
        and "BULL" not in candle
    )
    candle_ok = buy_candle_ok if is_buy else sell_candle_ok
    location_ok = any(
        tok in pa_check for tok in ("BOUNCE", "REJECT", "RETEST", "SWEEP", "DEMAND", "SUPPLY")
    )

    rr = reward / risk
    pa_suffix = f" · {pa_check_raw}" if pa_check_raw else ""

    if not room_ok:
        return "TIGHT_SR", f"{room_note}{pa_suffix}"
    if rr < 1.0:
        return "LOW_RR", f"RR {rr:.2f} < 1.0{pa_suffix}"
    if not (aligned_bos or candle_ok or location_ok):
        return "UNCONFIRMED", f"RR {rr:.2f} · awaiting BOS/candle/POI{pa_suffix}"
    if rr >= 1.5 and (aligned_bos or location_ok) and candle_ok:
        return "PRIME", f"RR {rr:.2f} · aligned PA & POI{pa_suffix}"
    if rr >= 1.25 and (aligned_bos or candle_ok or location_ok):
        return "CLEAR", f"RR {rr:.2f} · confirmed setup{pa_suffix}"
    return "WEAK_RR", f"RR {rr:.2f} · below 1.25 threshold{pa_suffix}"


def default_server_for(broker: str, acc_type: str) -> str:
    b = str(broker or "DERIV").upper()
    a = "LIVE" if str(acc_type or "DEMO").upper() in ("LIVE", "REAL") else "DEMO"
    return BROKER_DEFAULT_SERVERS.get(b, BROKER_DEFAULT_SERVERS["DERIV"]).get(a, "")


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


def is_weekend_synthetic_symbol(symbol: str, info: dict | None = None) -> bool:
    s_up = str(symbol or "").strip().upper()
    asset_up = str((info or {}).get("asset_class") or "").upper()
    return (
        is_boom_crash_symbol(symbol, info)
        or "VOLATILITY" in s_up
        or "VOLATILITY" in asset_up
        or "STEP" in s_up
        or "RANGE BREAK" in s_up
        or "JUMP" in s_up
        or "SYNTH" in asset_up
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


def format_star_rating(info: dict | None) -> tuple[int, str]:
    d = info or {}
    stars = int(d.get("strength_stars", 1) or 1)
    stars = max(1, min(5, stars))
    label = str(d.get("strength_stars_label") or ("★" * stars) + ("☆" * (5 - stars)))
    return stars, label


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


def compact_gate_badge(gate_reason: str, action_val: str, eligible_exec: bool) -> str:
    if eligible_exec and action_val in ("BUY", "SELL"):
        return "EXEC READY"
    if action_val == "READY (NO SIDE)":
        return "READY (NO SIDE)"
    if action_val.startswith("HOLD "):
        return "HOLD"
    gr = (gate_reason or "").strip().upper()
    if not gr:
        return action_val
    head = gr.split("|")[0].strip()
    if head.startswith("EXEC_READY"):
        return "READY (NO SIDE)"
    if head.startswith("TOO CLOSE"):
        return "TOO CLOSE"
    if head.startswith("WAIT_H1"):
        return "WAIT_H1"
    if head.startswith("NEWS"):
        return "NEWS LOCK"
    return head[:16]


def resolve_signal_state(info: dict) -> tuple[str, str, bool]:
    info = info or {}
    raw_action = str(info.get("action") or "WAIT").strip().upper()
    gate_reason = str(info.get("gate_reason") or "").strip().upper()

    hinted_side = ""
    for key in ("signal", "side", "direction", "pending_action", "hold_action", "recommended_action"):
        val = str(info.get(key) or "").strip().upper()
        if val in ("BUY", "SELL", "HOLD BUY", "HOLD SELL"):
            hinted_side = val
            break

    has_bridge_ready = bool(info.get("execution_eligible", False)) or gate_reason == "EXEC_READY"

    if raw_action in ("BUY", "SELL", "HOLD BUY", "HOLD SELL"):
        action_val = raw_action
    elif gate_reason == "EXEC_READY" and hinted_side in ("BUY", "SELL"):
        action_val = hinted_side
    elif gate_reason.startswith("HOLD") and hinted_side in ("BUY", "SELL"):
        action_val = f"HOLD {hinted_side}"
    elif has_bridge_ready:
        action_val = "READY (NO SIDE)"
    else:
        action_val = raw_action

    eligible_exec = has_bridge_ready and action_val in ("BUY", "SELL")
    gate_badge = compact_gate_badge(gate_reason, action_val, eligible_exec)
    return action_val, gate_badge, eligible_exec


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
    "cfg_bridge_url": BRIDGE_URL_DEFAULT,
    "cfg_bridge_secret": BRIDGE_SECRET_DEFAULT,
    "cfg_req_timeout": 8,
    "show_top_controls": False,
    "last_payload": None,
    "last_sync_time": None,
    "last_sync_ts": 0.0,
    "last_alert_response": None,
    "last_sms_test": None,
    "sms_live_verified": False,
    "auto_order_max_products": 2,
    "use_recommended_lot_for_auto": True,
    "login_broker": "DERIV",
    "login_server_input": "Deriv-Demo",
    "login_terminal_path": "",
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
            "bot_reply": "Welcome to Malika Action Price Edge! Please wait a moment while I check your message and get the exact reply ready for you.",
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
    "cfg_auto_exec_enabled": True,
    "cfg_auto_exec_all_ready": True,
    "cfg_auto_refresh": True,
    "cfg_fx_auto": True,
    "cfg_auto_pick": True,
    "cfg_trend_only_pick": True,
    "cfg_pick_cadence": "HOURLY",
    "cfg_pick_count": 2,
    "cfg_allowed_symbols": [],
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
    "cfg_htf_strict_all": True,
    "cfg_m1_pullback_filter": True,
    "cfg_min_spike_score": 62,
    "cfg_min_fx_score": 65,
    "cfg_cooldown_bars": 5,
    "cfg_block_tight_sr": True,
    "cfg_require_clean_sr_room": True,
    "cfg_block_weak_candles": True,
    "cfg_min_sr_tier": "MEDIUM",
    "cfg_max_sl_points": 0.0,
    "cfg_h1_sl_tp_on": True,
    "cfg_h1_sl_mult": 1.4,
    "cfg_h1_tp_rr": 2.0,
    "cfg_tp_order_target": "TP2",
    "cfg_use_manual_sl_tp": False,
    "cfg_manual_sl_points": 150.0,
    "cfg_manual_tp_points": 250.0,
    "cfg_trail_sl_on": True,
    "cfg_trail_start_usd": 0.50,
    "cfg_trail_step_usd": 0.25,
    "cfg_auto_exit_on_flip": True,
    "cfg_exit_confirm_bars": 2,
    "cfg_exit_cut_loss_on_flip": False,
    "cfg_lot": 0.20,
    "cfg_fx_lot": 0.05,
    "cfg_symbols": ["Boom 1000 Index", "Crash 1000 Index"],
    "today_ledger_only": False,
    "telem_filter": "All Markets",
    "telem_scope_user_set": False,
    "telem_actionable_only": False,
    "telem_full_cols": False,
    "telem_freeze_table": False,
    "telem_search": "",
}.items():
    if k not in st.session_state:
        st.session_state[k] = v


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
    action, _, _ = resolve_signal_state(info or {})
    _, stars_lbl = format_star_rating(info)
    entry_q, entry_note = evaluate_price_action_entry(info or {}, action)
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
    fakeout_txt = info.get("fakeout", "NONE")
    weakness_txt = info.get("weakness", "NONE")
    _, sr_line = format_sr_table_cells(info or {})
    rec_lot, _ = recommend_lot_size(balance_usd, symbol, info)
    msg = (
        f"⚡ {symbol} | {action} {stars_lbl} [{entry_q}]\n"
        f"Entry: {entry_px} | Rec Lot: {rec_lot}\n"
        f"SL: {sl_px} (-{sl_pips} pips)\n"
        f"TP1: {tp1_px} (+{tp1_pips} pips)\n"
        f"TP2: {tp2_px} (+{tp2_pips} pips)\n"
        f"TP3: {tp3_px} (+{tp3_pips} pips)\n"
        f"PA: {candle_txt} | Swings H/L: {sw_h}/{sw_l} ({bos_txt}) | Sweep: {fakeout_txt} | Weak: {weakness_txt} | {entry_note}\n"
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
    telem_keys = list((raw.get("symbol_telemetry") or {}).keys())
    if "active_symbols" not in raw:
        raw["active_symbols"] = (
            raw.get("picked_symbols")
            or raw.get("symbols")
            or [k for k in telem_keys if is_boom_crash_symbol(k)]
        )
    if "active_fx_symbols" not in raw:
        raw["active_fx_symbols"] = (
            raw.get("picked_fx_symbols")
            or [k for k in telem_keys if not is_boom_crash_symbol(k)]
            or ["EURUSD", "GBPUSD", "GOLD"]
        )
    return raw


def hydrate_from_payload(payload: dict, force: bool = False):
    if not payload or payload.get("status") != "connected":
        return
    if st.session_state.get("cfg_hydrated") and not force:
        return

    bool_map = {
        "auto_mode": "cfg_auto_mode",
        "auto_exec_enabled": "cfg_auto_exec_enabled",
        "auto_exec_all_ready": "cfg_auto_exec_all_ready",
        "forex_auto_enabled": "cfg_fx_auto",
        "auto_pick_enabled": "cfg_auto_pick",
        "trend_only_pick": "cfg_trend_only_pick",
        "use_daily_schedule": "cfg_use_schedule",
        "news_guard_enabled": "cfg_news_on",
        "news_block_boom_crash": "cfg_news_block_bc",
        "htf_trend_enabled": "cfg_htf_trend_on",
        "htf_confirm_h4_d1": "cfg_htf_confirm_h4_d1",
        "htf_strict_all_tf": "cfg_htf_strict_all",
        "m1_pullback_filter": "cfg_m1_pullback_filter",
        "block_tight_sr": "cfg_block_tight_sr",
        "require_clean_sr_room": "cfg_require_clean_sr_room",
        "block_weak_candles": "cfg_block_weak_candles",
        "h1_sl_tp_enabled": "cfg_h1_sl_tp_on",
        "use_manual_sl_tp": "cfg_use_manual_sl_tp",
        "trailing_sl_enabled": "cfg_trail_sl_on",
        "auto_exit_on_flip": "cfg_auto_exit_on_flip",
        "exit_cut_loss_on_flip": "cfg_exit_cut_loss_on_flip",
    }
    for p_key, s_key in bool_map.items():
        if p_key in payload:
            st.session_state[s_key] = bool(payload[p_key])

    if isinstance(payload.get("allowed_symbols"), list):
        st.session_state["cfg_allowed_symbols"] = list(payload["allowed_symbols"])
    if str(payload.get("min_sr_tier") or "").upper() in ("POOR", "MEDIUM", "STRONG"):
        st.session_state["cfg_min_sr_tier"] = str(payload["min_sr_tier"]).upper()
    if "max_sl_points" in payload:
        st.session_state["cfg_max_sl_points"] = float(payload["max_sl_points"])
    if "manual_sl_points" in payload:
        st.session_state["cfg_manual_sl_points"] = float(payload["manual_sl_points"])
    if "manual_tp_points" in payload:
        st.session_state["cfg_manual_tp_points"] = float(payload["manual_tp_points"])

    if "news_pre_lock_minutes" in payload:
        st.session_state["cfg_news_pre_min"] = max(1, int(payload["news_pre_lock_minutes"]))
    if "news_post_lock_minutes" in payload:
        st.session_state["cfg_news_post_min"] = max(0, int(payload["news_post_lock_minutes"]))
    if isinstance(payload.get("news_events"), list) and payload["news_events"]:
        st.session_state["cfg_news_events"] = list(payload["news_events"])

    if payload.get("auto_pick_cadence") in ("MINUTE", "HOURLY", "DAILY"):
        st.session_state["cfg_pick_cadence"] = payload["auto_pick_cadence"]
    if "auto_pick_count" in payload:
        st.session_state["cfg_pick_count"] = max(1, min(int(payload["auto_pick_count"]), 5))
    if payload.get("htf_primary") in ("H1", "H4", "D1"):
        st.session_state["cfg_htf_primary"] = payload["htf_primary"]
    if str(payload.get("tp_order_target") or "").upper() in ("TP1", "TP2", "TP3"):
        st.session_state["cfg_tp_order_target"] = str(payload["tp_order_target"]).upper()
    if "exit_confirm_bars" in payload:
        st.session_state["cfg_exit_confirm_bars"] = max(1, min(6, int(payload["exit_confirm_bars"])))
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
    req_timeout = max(int(timeout or 8), 8)
    try:
        r = requests.get(f"{base_url}/state", timeout=req_timeout)
        r.raise_for_status()
        payload = normalize_state_payload(r.json())
    except Exception:
        fallback_syms = list(dict.fromkeys(clean_bc_list(symbols) + MAJOR_FOREX_PAIRS))
        r = requests.get(
            f"{base_url}/status",
            params={
                "secret": bridge_secret,
                "symbols": ",".join(fallback_syms),
                "timeframe": "M1",
                "use_daily_schedule": use_sched,
            },
            timeout=req_timeout,
        )
        r.raise_for_status()
        payload = normalize_state_payload(r.json())
    st.session_state["last_payload"] = payload
    if payload.get("status") == "connected":
        now_dt = datetime.now()
        st.session_state["last_sync_time"] = now_dt.strftime("%H:%M:%S")
        st.session_state["last_sync_ts"] = now_dt.timestamp()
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
        "auto_exec_enabled": bool(st.session_state.get("cfg_auto_exec_enabled", True)),
        "auto_exec_all_ready": bool(st.session_state.get("cfg_auto_exec_all_ready", True)),
        "forex_auto_enabled": bool(st.session_state["cfg_fx_auto"]),
        "auto_pick_enabled": bool(st.session_state["cfg_auto_pick"]),
        "trend_only_pick": bool(st.session_state["cfg_trend_only_pick"]),
        "auto_pick_cadence": st.session_state["cfg_pick_cadence"],
        "auto_pick_count": int(st.session_state["cfg_pick_count"]),
        "force_repick": bool(force_repick),
        "allowed_symbols": list(st.session_state.get("cfg_allowed_symbols") or []),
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
        "htf_strict_all_tf": bool(st.session_state.get("cfg_htf_strict_all", True)),
        "m1_pullback_filter": bool(st.session_state["cfg_m1_pullback_filter"]),
        "min_spike_score": int(st.session_state["cfg_min_spike_score"]),
        "min_fx_score": int(st.session_state["cfg_min_fx_score"]),
        "cooldown_bars": int(st.session_state["cfg_cooldown_bars"]),
        "block_tight_sr": bool(st.session_state.get("cfg_block_tight_sr", True)),
        "require_clean_sr_room": bool(st.session_state.get("cfg_require_clean_sr_room", True)),
        "block_weak_candles": bool(st.session_state.get("cfg_block_weak_candles", True)),
        "min_sr_tier": str(st.session_state.get("cfg_min_sr_tier", "MEDIUM")).upper(),
        "max_sl_points": float(st.session_state.get("cfg_max_sl_points", 0.0)),
        "h1_sl_tp_enabled": bool(st.session_state["cfg_h1_sl_tp_on"]),
        "h1_sl_atr_mult": float(st.session_state["cfg_h1_sl_mult"]),
        "h1_tp_rr": float(st.session_state["cfg_h1_tp_rr"]),
        "tp_order_target": str(st.session_state.get("cfg_tp_order_target", "TP2")).upper(),
        "use_recommended_sl_tp": True,
        "use_manual_sl_tp": bool(st.session_state.get("cfg_use_manual_sl_tp", False)),
        "manual_sl_points": float(st.session_state.get("cfg_manual_sl_points", 150.0)),
        "manual_tp_points": float(st.session_state.get("cfg_manual_tp_points", 250.0)),
        "use_recommended_lot": use_rec_lot,
        "trailing_sl_enabled": bool(st.session_state["cfg_trail_sl_on"]),
        "trail_start_dollars": float(st.session_state["cfg_trail_start_usd"]),
        "trail_step_dollars": float(st.session_state["cfg_trail_step_usd"]),
        "auto_exit_on_flip": bool(st.session_state.get("cfg_auto_exit_on_flip", True)),
        "exit_confirm_bars": int(st.session_state.get("cfg_exit_confirm_bars", 2)),
        "exit_cut_loss_on_flip": bool(st.session_state.get("cfg_exit_cut_loss_on_flip", False)),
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


def send_africastalking_sms_alert(phone: str, message: str) -> tuple[bool, str]:
    recipients = parse_phone_numbers(phone)
    if not recipients:
        return False, "Invalid phone number"
    try:
        res = send_signal_sms(
            message=message,
            recipients=recipients,
            username=st.session_state.get("at_username"),
            api_key=st.session_state.get("at_api_key"),
            use_sandbox=bool(st.session_state.get("at_use_sandbox", True)),
            sender_id=st.session_state.get("at_sender_id"),
        )
        return True, json.dumps(res)[:180]
    except Exception as exc:
        return False, str(exc)


def send_make_webhook_alert(
    webhook_url: str,
    channel: str,
    recipient: str,
    symbol: str,
    message: str,
    timeout: int = 10,
) -> tuple[bool, str]:
    if not webhook_url:
        return False, "Webhook URL missing"
    try:
        r = requests.post(
            webhook_url,
            json={
                "channel": channel,
                "recipient": recipient,
                "symbol": symbol,
                "message": message,
                "source": "Malika_PAA",
            },
            timeout=timeout,
        )
        return (200 <= r.status_code < 300), f"HTTP {r.status_code}"
    except Exception as exc:
        return False, str(exc)


def send_telegram_alert(bot_token: str, chat_id: str, message: str, timeout: int = 10) -> tuple[bool, str]:
    if not bot_token or not chat_id:
        return False, "Telegram token/chat_id missing"
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{bot_token.strip()}/sendMessage",
            json={"chat_id": chat_id.strip(), "text": message},
            timeout=timeout,
        )
        return (200 <= r.status_code < 300), f"HTTP {r.status_code}"
    except Exception as exc:
        return False, str(exc)


def send_email_alert(recipient: str, subject: str, message: str) -> tuple[bool, str]:
    host = str(st.session_state.get("smtp_host") or "").strip()
    port = int(st.session_state.get("smtp_port") or 587)
    user = str(st.session_state.get("smtp_user") or "").strip()
    pwd = str(st.session_state.get("smtp_pass") or "")
    sender = str(st.session_state.get("smtp_from") or user).strip()
    if not host or not sender:
        return False, "SMTP host/sender not configured"
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = sender
        msg["To"] = recipient
        msg.set_content(message)
        with smtplib.SMTP(host, port, timeout=12) as srv:
            if st.session_state.get("smtp_use_tls", True):
                srv.starttls()
            if user:
                srv.login(user, pwd)
            srv.send_message(msg)
        return True, "SMTP sent"
    except Exception as exc:
        return False, str(exc)


def dispatch_bulk_pips_alert(
    bridge_url: str,
    bridge_secret: str,
    symbol: str,
    channel: str,
    phones: list[str],
    custom_message: str,
    telem_info: dict,
    timeout: int = 15,
    webhook_url: str = "",
    wa_token: str = "",
    wa_phone_id: str = "",
    emails: list[str] | None = None,
    tiktok_targets: list[str] | None = None,
    include_cta: bool = True,
    balance_usd: float = 0.0,
):
    msg = (custom_message or "").strip() or build_default_alert_message(
        symbol, telem_info or {}, include_cta=include_cta, balance_usd=balance_usd
    )
    results = []
    ch = str(channel or "ALL_IN_ONE").upper()
    emails = emails or []
    tiktok_targets = tiktok_targets or []

    if ch in ("SMS_ONLY", "ALL_IN_ONE"):
        for ph in phones:
            ok, det = send_africastalking_sms_alert(ph, msg)
            results.append({"channel": "SMS", "recipient": ph, "ok": ok, "detail": det})

    if ch in ("WHATSAPP_ONLY", "ALL_IN_ONE"):
        for ph in phones:
            if webhook_url:
                ok, det = send_make_webhook_alert(webhook_url, "WHATSAPP", ph, symbol, msg, timeout=timeout)
            elif wa_token and wa_phone_id:
                try:
                    r = requests.post(
                        f"https://graph.facebook.com/v20.0/{wa_phone_id}/messages",
                        headers={"Authorization": f"Bearer {wa_token}"},
                        json={
                            "messaging_product": "whatsapp",
                            "to": ph.lstrip("+"),
                            "type": "text",
                            "text": {"body": msg},
                        },
                        timeout=timeout,
                    )
                    ok, det = (200 <= r.status_code < 300), f"HTTP {r.status_code}"
                except Exception as exc:
                    ok, det = False, str(exc)
            else:
                ok, det = False, "WhatsApp webhook/API not configured"
            results.append({"channel": "WHATSAPP", "recipient": ph, "ok": ok, "detail": det})

    if ch in ("TELEGRAM", "ALL_IN_ONE"):
        tg_tok = str(st.session_state.get("tg_bot_token") or "").strip()
        tg_ids = parse_list_items(str(st.session_state.get("tg_chat_ids_raw") or ""))
        for cid in tg_ids:
            ok, det = send_telegram_alert(tg_tok, cid, msg, timeout=timeout)
            results.append({"channel": "TELEGRAM", "recipient": cid, "ok": ok, "detail": det})

    if ch in ("EMAIL", "ALL_IN_ONE"):
        for em in emails:
            ok, det = send_email_alert(em, f"Malika P.A.A Signal: {symbol}", msg)
            results.append({"channel": "EMAIL", "recipient": em, "ok": ok, "detail": det})

    if ch in ("TIKTOK", "ALL_IN_ONE"):
        tt_url = str(st.session_state.get("tiktok_endpoint_url") or "").strip()
        for tgt in tiktok_targets:
            if tt_url:
                ok, det = send_make_webhook_alert(tt_url, "TIKTOK", tgt, symbol, msg, timeout=timeout)
            else:
                ok, det = False, "TikTok endpoint not configured"
            results.append({"channel": "TIKTOK", "recipient": tgt, "ok": ok, "detail": det})

    sent_cnt = sum(1 for r in results if r["ok"])
    total_cnt = len(results)
    resp_json = {
        "ok": total_cnt > 0 and sent_cnt == total_cnt,
        "partial": total_cnt > 0 and 0 < sent_cnt < total_cnt,
        "symbol": symbol,
        "channel": ch,
        "total_phones": total_cnt,
        "sent_count": sent_cnt,
        "message": msg,
        "results": results,
        "error": "" if total_cnt > 0 else "No recipients configured for selected channel.",
    }
    st.session_state["last_alert_response"] = resp_json
    return resp_json


def process_incoming_customer_chat(customer: str, channel: str, msg_text: str, timeout: int = 10) -> dict:
    kw_list = [k.strip().lower() for k in parse_list_items(st.session_state.get("chat_auto_keywords_raw") or "")]
    max_len = int(st.session_state.get("chat_auto_max_len") or 65)
    low = msg_text.strip().lower()
    is_simple = (len(low) <= max_len and "?" not in low) or any(k and k in low for k in kw_list)
    if is_simple:
        reply = str(st.session_state.get("chat_auto_reply_template") or "")
        status = "AUTO_REPLIED"
    else:
        reply = str(st.session_state.get("chat_wait_reply_template") or "")
        status = "NEEDS_YOUR_FEED"
        admin_cid = str(st.session_state.get("admin_notify_chat_id") or "").strip()
        tg_tok = str(st.session_state.get("tg_bot_token") or "").strip()
        if admin_cid and tg_tok:
            send_telegram_alert(tg_tok, admin_cid, f"Needs feed ({channel}) {customer}: {msg_text}", timeout=timeout)

    thread = {
        "id": f"th_{int(datetime.now().timestamp() * 1000)}",
        "customer": customer,
        "channel": channel,
        "customer_msg": msg_text,
        "status": status,
        "bot_reply": reply,
        "your_feed": "",
        "updated_at": datetime.now().strftime("%H:%M:%S"),
    }
    threads = list(st.session_state.get("chat_threads") or [])
    threads.insert(0, thread)
    st.session_state["chat_threads"] = threads[:60]
    return thread


def maybe_send_automatic_signal_sms(
    telem: dict,
    bridge_url: str,
    bridge_secret: str,
    req_timeout: int,
    balance_usd: float = 0.0,
):
    if not st.session_state.get("auto_sms_alerts_enabled"):
        return
    phones = parse_phone_numbers(st.session_state.get("alert_phones_raw") or "")
    if not phones:
        return
    seen_keys = set(st.session_state.get("sent_auto_signal_keys") or [])
    new_keys = []
    ch = str(st.session_state.get("auto_sms_channel") or "SMS_ONLY")
    for sym, info in (telem or {}).items():
        if not isinstance(info, dict) or not info.get("execution_eligible"):
            continue
        action, _, _ = resolve_signal_state(info)
        if action not in ("BUY", "SELL"):
            continue
        entry_q, _ = evaluate_price_action_entry(info, action)
        if entry_q in BLOCKED_ENTRY_QUALITIES:
            continue
        sig_key = str(info.get("event_key") or f"{sym}:{action}:{info.get('bar_time', '')}")
        if sig_key in seen_keys:
            continue
        msg = build_default_alert_message(
            sym, info, include_cta=bool(st.session_state.get("include_welcome_cta", True)), balance_usd=balance_usd
        )
        res = dispatch_bulk_pips_alert(
            bridge_url=bridge_url,
            bridge_secret=bridge_secret,
            symbol=sym,
            channel=ch,
            phones=phones,
            custom_message=msg,
            telem_info=info,
            timeout=max(req_timeout, 12),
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
        render_safe_dataframe(preview_df, width="stretch", hide_index=True)
        if len(results_list) > 50:
            st.caption(f"Showing first 50 of {len(results_list)} delivery results.")


def render_pips_breakdown_panel(symbol: str, info: dict, balance_usd: float = 0.0):
    action, _, _ = resolve_signal_state(info or {})
    _, stars_lbl = format_star_rating(info)
    entry_q, entry_note = evaluate_price_action_entry(info or {}, action)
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
    fakeout_txt = info.get("fakeout", "NONE")
    weakness_txt = info.get("weakness", "NONE")
    sl_usd = info.get("rec_sl_usd", 0.0)
    tp_usd = info.get("rec_tp_usd", 0.0)

    st.markdown(
        f"#### 📏 Pips Breakdown & Price Action — {symbol} ({action} · {stars_lbl} · `{entry_q}`) · **Rec Lot: `{rec_lot}`** ({tier_lbl}) · **{sr_badge}**"
    )
    if entry_q in BLOCKED_ENTRY_QUALITIES:
        st.warning(f"Entry quality guard triggered (`{entry_q}`): {entry_note}")
    st.caption(
        f"Entry Check: **{entry_note}** | Candle/Shape: **{candle_txt}** | Swings High/Low: **{sw_h} / {sw_l}** ({bos_txt}) | "
        f"Sweep: **{fakeout_txt}** | Weakness: **{weakness_txt}** | "
        f"Est Risk/Reward: **-${sl_usd:.2f} / +${tp_usd:.2f}** | Levels: {sr_detail}"
    )
    p1, p2, p3, p4, p5, p6 = st.columns(6)
    with p1:
        st.metric("Entry", f"{entry_px}", delta=entry_q)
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
    render_safe_dataframe(pips_df, width="stretch", hide_index=True)

    htf_sw = info.get("htf_swings") or {}
    if htf_sw:
        st.markdown("**Multi-Timeframe Swing Highs / Lows, BOS & Sweeps**")
        sw_rows = [
            {
                "Timeframe": tf_k,
                "Swing High": v.get("high", "-"),
                "Swing Low": v.get("low", "-"),
                "Break of Structure": v.get("bos", "NONE"),
                "Fakeout / Sweep": v.get("fakeout", "NONE"),
                "Trend Weakness": v.get("weakness", "NONE"),
            }
            for tf_k, v in htf_sw.items()
            if isinstance(v, dict)
        ]
        if sw_rows:
            render_safe_dataframe(pd.DataFrame(sw_rows), width="stretch", hide_index=True)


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
            render_safe_dataframe(pd.DataFrame(r_rows), width="stretch", hide_index=True)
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
            render_safe_dataframe(pd.DataFrame(s_rows), width="stretch", hide_index=True)
        else:
            st.caption("No support levels below current price in this view.")


def render_sms_pips_and_chat_panel(bridge_secret_val: str, symbol_options: list[str] | None = None):
    st.divider()
    st.markdown("#### 📱 Independent SMS Pips & Two-Way Chat (`sms_alert.py` :8001)")

    chat_snap = {"auto_reply": True, "chat_history": []}
    service_online = False
    try:
        resp = urllib.request.urlopen(f"{SMS_SERVICE_URL}/chat", timeout=2)
        if 200 <= resp.status < 300:
            chat_snap = json.loads(resp.read().decode("utf-8", errors="replace"))
            service_online = True
    except Exception:
        pass

    if not service_online:
        st.caption(f"SMS service offline ({SMS_SERVICE_URL}) — run `python sms_alert.py` in its own terminal.")

    auto_reply_val = st.checkbox(
        "Auto-Reply to Incoming Customer SMS",
        value=bool(chat_snap.get("auto_reply", True)),
        key="sms_auto_reply_chk",
    )
    if service_online and auto_reply_val != bool(chat_snap.get("auto_reply", True)):
        try:
            req = urllib.request.Request(
                f"{SMS_SERVICE_URL}/config",
                data=json.dumps({"secret": bridge_secret_val, "auto_reply": auto_reply_val}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            urllib.request.urlopen(req, timeout=4)
        except Exception as exc:
            st.warning(f"Could not update auto-reply: {exc}")

    msg_mode = st.radio(
        "Choose Message Kind",
        options=["PIPS", "CUSTOM"],
        horizontal=True,
        key="sms_msg_type_radio",
    )

    phone_input = st.text_input(
        "Customer Phone (E.164)",
        value="",
        placeholder="+2557XXXXXXXX",
        key="sms_customer_phone",
    )

    syms = symbol_options or ["GOLD", "EURUSD", "GBPUSD", "Boom 1000 Index", "Crash 1000 Index"]
    selected_sym = syms[0]
    custom_txt = ""

    if msg_mode == "PIPS":
        selected_sym = st.selectbox("Symbol for Pips Alert", options=syms, key="sms_pips_symbol")
    else:
        custom_txt = st.text_area(
            "Custom Message for Customers",
            value="",
            placeholder="Write anything your customers need to know...",
            height=90,
            key="sms_custom_text",
        )

    if st.button("Send via SMS Service", key="sms_send_btn", width="stretch"):
        payload = {
            "secret": bridge_secret_val,
            "message_type": msg_mode,
            "symbol": selected_sym,
            "phone_number": phone_input.strip(),
            "custom_message": custom_txt.strip(),
            "provider": "AUTO",
        }
        try:
            req = urllib.request.Request(
                f"{SMS_SERVICE_URL}/send",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                res_data = json.loads(resp.read().decode("utf-8", errors="replace"))
            if res_data.get("ok"):
                st.success(f"Sent ({msg_mode}): {res_data.get('detail', '')}")
            else:
                st.error(res_data.get("error") or res_data.get("detail") or "SMS send failed")
        except Exception as exc:
            st.error(f"Request failed: {exc}")

    st.markdown("**Live SMS Two-Way Chat Log**")
    history = chat_snap.get("chat_history") or []
    if not history:
        st.caption("No SMS chat turns logged yet.")
    else:
        for turn in history[:12]:
            direction = turn.get("dir", "IN")
            who = "Bot -> Customer" if direction == "OUT" else f"Customer ({turn.get('phone', '')})"
            st.markdown(f"`[{turn.get('time', '')}]` **{who}:** {turn.get('text', '')}")


def render_control_center(prefix: str):
    bridge_url = st.session_state["cfg_bridge_url"]
    bridge_secret = st.session_state["cfg_bridge_secret"]
    req_timeout = int(st.session_state["cfg_req_timeout"])

    with st.popover("🔐 MT5 Login & Bridge", width="stretch"):
        bridge_url = st.text_input("Bridge URL", value=bridge_url, key=f"{prefix}_bridge_url")
        bridge_secret = st.text_input("Bridge Secret Key", value=bridge_secret, type="password", key=f"{prefix}_bridge_secret")
        req_timeout = st.slider("Timeout (sec)", min_value=5, max_value=45, value=req_timeout, key=f"{prefix}_timeout")
        st.session_state["cfg_bridge_url"] = bridge_url
        st.session_state["cfg_bridge_secret"] = bridge_secret
        st.session_state["cfg_req_timeout"] = req_timeout

        st.divider()
        acc_type = st.radio("Environment", ["DEMO", "LIVE"], horizontal=True, key=f"{prefix}_acc_type")
        prev_broker = st.session_state.get("login_broker", "DERIV")
        prev_acc = st.session_state.get("login_last_acc_type", acc_type)
        selected_broker = st.selectbox(
            "Broker (Deriv / Exness / Headway)",
            options=BROKER_OPTIONS,
            index=BROKER_OPTIONS.index(prev_broker) if prev_broker in BROKER_OPTIONS else 0,
            key=f"{prefix}_broker",
        )
        if selected_broker != prev_broker or acc_type != prev_acc:
            st.session_state["login_broker"] = selected_broker
            st.session_state["login_last_acc_type"] = acc_type
            st.session_state["login_server_input"] = default_server_for(selected_broker, acc_type)

        login_id = st.number_input("Account ID", value=41028777, step=1, key=f"{prefix}_login_id")
        password = st.text_input("Password", type="password", key=f"{prefix}_password")
        server = st.text_input(
            "Server",
            value=st.session_state.get("login_server_input", default_server_for(selected_broker, acc_type)),
            key=f"{prefix}_server",
        )
        st.session_state["login_server_input"] = server
        terminal_path = st.text_input(
            "MT5 Terminal Path (.exe, optional)",
            value=st.session_state.get("login_terminal_path", ""),
            placeholder="e.g. C:\\Program Files\\MetaTrader 5 EXNESS\\terminal64.exe",
            key=f"{prefix}_term_path",
        )
        st.session_state["login_terminal_path"] = terminal_path

        if st.button("Connect / Login MT5", width="stretch", key=f"{prefix}_login_btn"):
            try:
                r = requests.post(
                    f"{bridge_url.rstrip('/')}/login",
                    json={
                        "secret": bridge_secret,
                        "login": int(login_id),
                        "password": password,
                        "account_type": acc_type,
                        "broker": selected_broker,
                        "server": server,
                        "terminal_path": terminal_path.strip(),
                        "save_login": True,
                    },
                    timeout=max(req_timeout, 12),
                )
                data = r.json()
                if data.get("status") == "success":
                    st.success(data.get("message", "Connected"))
                else:
                    st.error(data.get("message", "Login failed"))
            except Exception as exc:
                st.error(f"Bridge error: {exc}")

    auto_spike_val = st.toggle(
        "⚡ Auto Execution (B/C M1 + FX/GOLD H1)",
        value=bool(st.session_state["cfg_auto_mode"]),
        key=f"{prefix}_auto_mode",
    )
    auto_exec_val = st.toggle(
        "🤖 Allow Order Dispatch (EXEC_READY)",
        value=bool(st.session_state.get("cfg_auto_exec_enabled", True)),
        key=f"{prefix}_auto_exec_on",
    )
    auto_all_ready_val = st.checkbox(
        "Execute All Ready Pairs (Beyond Top Picks)",
        value=bool(st.session_state.get("cfg_auto_exec_all_ready", True)),
        key=f"{prefix}_auto_all_ready",
    )
    mode_changed = (
        auto_spike_val != bool(st.session_state["cfg_auto_mode"])
        or auto_exec_val != bool(st.session_state.get("cfg_auto_exec_enabled", True))
        or auto_all_ready_val != bool(st.session_state.get("cfg_auto_exec_all_ready", True))
    )
    if mode_changed:
        st.session_state["cfg_auto_mode"] = auto_spike_val
        st.session_state["cfg_auto_exec_enabled"] = auto_exec_val
        st.session_state["cfg_auto_exec_all_ready"] = auto_all_ready_val
        try:
            push_mode_settings(bridge_url, bridge_secret, st.session_state["cfg_symbols"], req_timeout)
            st.toast(f"Auto Execution {'ON' if (auto_spike_val and auto_exec_val) else 'OFF'}")
        except Exception as exc:
            st.error(f"Mode update failed: {exc}")

    with st.popover("🎯 Allowed Pairs Lock (Empty = All)", width="stretch"):
        cur_payload_p = st.session_state.get("last_payload") or {}
        telem_syms_p = list((cur_payload_p.get("symbol_telemetry") or {}).keys())
        pair_options = list(dict.fromkeys(telem_syms_p + ALL_ALERT_SYMBOLS))
        cur_allowed = [s for s in (st.session_state.get("cfg_allowed_symbols") or []) if s in pair_options]
        picked_allowed = st.multiselect(
            "Trade ONLY these pairs (empty = ALL as current)",
            options=pair_options,
            default=cur_allowed,
            key=f"{prefix}_allowed_pairs",
        )
        c_p1, c_p2 = st.columns(2)
        with c_p1:
            if st.button("Apply Pair Lock", width="stretch", key=f"{prefix}_apply_pairs"):
                st.session_state["cfg_allowed_symbols"] = list(picked_allowed)
                try:
                    push_mode_settings(bridge_url, bridge_secret, st.session_state["cfg_symbols"], req_timeout)
                    st.success(f"Locked to {len(picked_allowed)} pair(s)" if picked_allowed else "Unlocked: ALL pairs")
                except Exception as exc:
                    st.error(f"Failed: {exc}")
        with c_p2:
            if st.button("All Pairs (Default)", width="stretch", key=f"{prefix}_clear_pairs"):
                st.session_state["cfg_allowed_symbols"] = []
                try:
                    push_mode_settings(bridge_url, bridge_secret, st.session_state["cfg_symbols"], req_timeout)
                    st.info("Bot set to ALL pairs")
                except Exception as exc:
                    st.error(f"Failed: {exc}")

    with st.popover("🛑 Manual SL / TP Override", width="stretch"):
        st.session_state["cfg_use_manual_sl_tp"] = st.toggle(
            "Use Manual SL / TP Points on Orders",
            value=bool(st.session_state.get("cfg_use_manual_sl_tp", False)),
            key=f"{prefix}_manual_sltp_toggle",
        )
        st.session_state["cfg_manual_sl_points"] = st.number_input(
            "Manual SL (points)",
            min_value=1.0,
            max_value=5000.0,
            value=float(st.session_state.get("cfg_manual_sl_points", 150.0)),
            step=10.0,
            key=f"{prefix}_manual_sl_pts",
        )
        st.session_state["cfg_manual_tp_points"] = st.number_input(
            "Manual TP (points)",
            min_value=1.0,
            max_value=10000.0,
            value=float(st.session_state.get("cfg_manual_tp_points", 250.0)),
            step=10.0,
            key=f"{prefix}_manual_tp_pts",
        )
        if st.button("Apply Manual SL / TP", width="stretch", key=f"{prefix}_apply_sltp"):
            try:
                push_mode_settings(bridge_url, bridge_secret, st.session_state["cfg_symbols"], req_timeout)
                st.success("Manual SL/TP synced to bridge")
            except Exception as exc:
                st.error(f"Failed: {exc}")

    with st.popover("📰 Economic News Guard", width="stretch"):
        st.session_state["cfg_news_on"] = st.toggle(
            "Enable News Guard", value=bool(st.session_state["cfg_news_on"]), key=f"{prefix}_news_on"
        )
        st.session_state["cfg_news_pre_min"] = st.number_input(
            "Lock Before Event (min)", min_value=1, max_value=240, value=int(st.session_state["cfg_news_pre_min"]), key=f"{prefix}_news_pre"
        )
        st.session_state["cfg_news_post_min"] = st.number_input(
            "Lock After Event (min)", min_value=0, max_value=240, value=int(st.session_state["cfg_news_post_min"]), key=f"{prefix}_news_post"
        )
        st.session_state["cfg_news_block_bc"] = st.checkbox(
            "Also Pause Boom/Crash on High News", value=bool(st.session_state["cfg_news_block_bc"]), key=f"{prefix}_news_bc"
        )

        st.divider()
        st.markdown("**Quick-Arm Test Alert**")
        q_col1, q_col2 = st.columns(2)
        with q_col1:
            if st.button("⏱️ Test 15m Alert", width="stretch", key=f"{prefix}_t15"):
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
            if st.button("⏱️ Test 1h Alert", width="stretch", key=f"{prefix}_t60"):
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
        new_ccy = st.selectbox("Currency", CURRENCIES, index=0, key=f"{prefix}_new_ccy")
        new_title = st.text_input("Event Name", value="NFP / CPI / Rate Decision", key=f"{prefix}_new_title")
        new_time = st.text_input("Event Time (HH:MM, 24h)", value=(datetime.now() + timedelta(minutes=15)).strftime("%H:%M"), key=f"{prefix}_new_time")
        new_active = st.checkbox("Active Now", value=True, key=f"{prefix}_new_active")

        if st.button("➕ Save News Event & Sync", width="stretch", key=f"{prefix}_save_ev"):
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
                key=f"{prefix}_news_ev_en_{idx}_{ev.get('id', idx)}",
            )
            updated_events.append({**ev, "enabled": en})

        c_ev1, c_ev2 = st.columns(2)
        with c_ev1:
            if st.button("Apply News Guard", width="stretch", key=f"{prefix}_apply_news"):
                st.session_state["cfg_news_events"] = updated_events
                try:
                    push_mode_settings(bridge_url, bridge_secret, st.session_state["cfg_symbols"], req_timeout)
                    st.success("News guard updated")
                except Exception as exc:
                    st.error(f"Failed: {exc}")
        with c_ev2:
            if st.button("Clear Events", width="stretch", key=f"{prefix}_clear_news"):
                st.session_state["cfg_news_events"] = []
                try:
                    push_mode_settings(bridge_url, bridge_secret, st.session_state["cfg_symbols"], req_timeout)
                    st.success("Cleared")
                except Exception as exc:
                    st.error(f"Failed: {exc}")

    with st.popover("🔄 Unified Schedule & Top Priorities", width="stretch"):
        st.session_state["cfg_auto_pick"] = st.toggle(
            "Auto-Pick Top Action-Price Pairs",
            value=st.session_state["cfg_auto_pick"],
            key=f"{prefix}_auto_pick",
        )
        st.session_state["cfg_trend_only_pick"] = st.toggle(
            "Prioritize Aligned Trends Only",
            value=st.session_state["cfg_trend_only_pick"],
            key=f"{prefix}_trend_pick",
        )
        cad_opts = ["MINUTE", "HOURLY", "DAILY"]
        st.session_state["cfg_pick_cadence"] = st.selectbox(
            "Scanner Cadence",
            options=cad_opts,
            index=cad_opts.index(st.session_state["cfg_pick_cadence"]),
            key=f"{prefix}_cadence",
        )

        pick_options = [1, 2, 3, 4, 5]
        current_pick = int(st.session_state.get("cfg_pick_count", 2))
        if current_pick not in pick_options:
            current_pick = 2
        st.session_state["cfg_pick_count"] = st.radio(
            "Top B/C Pairs Count",
            options=pick_options,
            index=pick_options.index(current_pick),
            horizontal=True,
            key=f"{prefix}_pick_count",
        )
        st.divider()
        st.session_state["cfg_use_schedule"] = st.toggle(
            "Daily Rotation Priority (Boom/Crash + Forex + GOLD)",
            value=st.session_state["cfg_use_schedule"],
            key=f"{prefix}_use_sched",
        )
        today_name = datetime.now().strftime("%A")
        st.caption(f"Today ({today_name}) Schedule: {', '.join(FALLBACK_WEEKLY_SCHEDULE.get(today_name, []))}")

        if not st.session_state["cfg_auto_pick"]:
            picked = st.multiselect(
                "Manual B/C Pairs (Deriv Boom & Crash)",
                options=ALL_BOOM_CRASH,
                default=[s for s in clean_bc_list(st.session_state["cfg_symbols"]) if s in ALL_BOOM_CRASH],
                key=f"{prefix}_manual_bc",
            )
            st.session_state["cfg_symbols"] = clean_bc_list(picked)

        if st.button("Apply & Re-Pick Now", width="stretch", key=f"{prefix}_repick"):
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

    with st.popover("🧠 Price Action Rules & SL/TP", width="stretch"):
        st.session_state["cfg_htf_trend_on"] = st.toggle(
            "Require HTF Structure Alignment", value=bool(st.session_state["cfg_htf_trend_on"]), key=f"{prefix}_htf_on"
        )
        st.session_state["cfg_htf_confirm_h4_d1"] = st.toggle(
            "Confirm H1 with H4 / D1 Trend", value=bool(st.session_state["cfg_htf_confirm_h4_d1"]), key=f"{prefix}_htf_h4"
        )
        st.session_state["cfg_htf_strict_all"] = st.toggle(
            "Strict All-TF Alignment (D1 + H4 + H1 Must Match)",
            value=bool(st.session_state.get("cfg_htf_strict_all", True)),
            key=f"{prefix}_htf_strict",
        )
        st.session_state["cfg_m1_pullback_filter"] = st.toggle(
            "M1 Pullback / Structure Filter", value=bool(st.session_state["cfg_m1_pullback_filter"]), key=f"{prefix}_m1_pb"
        )
        st.session_state["cfg_min_spike_score"] = st.slider(
            "Min Boom/Crash PA Score", 45, 95, int(st.session_state["cfg_min_spike_score"]), key=f"{prefix}_min_bc"
        )
        st.session_state["cfg_min_fx_score"] = st.slider(
            "Min Forex/GOLD PA Score", 45, 95, int(st.session_state["cfg_min_fx_score"]), key=f"{prefix}_min_fx"
        )
        st.divider()
        st.session_state["cfg_block_tight_sr"] = st.toggle(
            "Block TIGHT_SR / Wall Entries",
            value=bool(st.session_state.get("cfg_block_tight_sr", True)),
            key=f"{prefix}_blk_tight_sr",
        )
        st.session_state["cfg_require_clean_sr_room"] = st.toggle(
            "Require Clean S/R Room",
            value=bool(st.session_state.get("cfg_require_clean_sr_room", True)),
            key=f"{prefix}_req_sr_room",
        )
        st.session_state["cfg_block_weak_candles"] = st.toggle(
            "Block Exhausted / Shrinking Candles",
            value=bool(st.session_state.get("cfg_block_weak_candles", True)),
            key=f"{prefix}_blk_weak_c",
        )
        sr_tiers = ["POOR", "MEDIUM", "STRONG"]
        cur_tier = str(st.session_state.get("cfg_min_sr_tier", "MEDIUM")).upper()
        st.session_state["cfg_min_sr_tier"] = st.selectbox(
            "Min Entry-Side S/R Strength",
            options=sr_tiers,
            index=sr_tiers.index(cur_tier) if cur_tier in sr_tiers else 1,
            key=f"{prefix}_min_sr_tier",
        )
        st.session_state["cfg_max_sl_points"] = st.number_input(
            "Max Auto SL Distance (points, 0 = off)",
            min_value=0.0,
            max_value=5000.0,
            value=float(st.session_state.get("cfg_max_sl_points", 0.0)),
            step=25.0,
            key=f"{prefix}_max_sl_pts",
        )
        st.divider()
        st.session_state["cfg_h1_sl_mult"] = st.number_input(
            "SL ATR Multiplier", min_value=0.3, max_value=5.0, value=float(st.session_state["cfg_h1_sl_mult"]), step=0.1, key=f"{prefix}_sl_mult"
        )
        st.session_state["cfg_h1_tp_rr"] = st.number_input(
            "TP Risk:Reward Ratio", min_value=1.0, max_value=6.0, value=float(st.session_state["cfg_h1_tp_rr"]), step=0.25, key=f"{prefix}_tp_rr"
        )
        tp_opts = ["TP1", "TP2", "TP3"]
        cur_tp_target = str(st.session_state.get("cfg_tp_order_target", "TP2")).upper()
        st.session_state["cfg_tp_order_target"] = st.selectbox(
            "MT5 Order TP Target",
            options=tp_opts,
            index=tp_opts.index(cur_tp_target) if cur_tp_target in tp_opts else 1,
            key=f"{prefix}_tp_target",
        )
        st.session_state["cfg_trail_sl_on"] = st.toggle(
            "Trailing Profit Lock SL", value=bool(st.session_state["cfg_trail_sl_on"]), key=f"{prefix}_trail"
        )
        st.divider()
        st.session_state["cfg_auto_exit_on_flip"] = st.toggle(
            "Auto-Exit on Confirmed Reversal", value=bool(st.session_state.get("cfg_auto_exit_on_flip", True)), key=f"{prefix}_exit_flip"
        )
        st.session_state["cfg_exit_confirm_bars"] = st.slider(
            "Reversal Confirm Bars", 1, 6, int(st.session_state.get("cfg_exit_confirm_bars", 2)), key=f"{prefix}_exit_bars"
        )
        st.session_state["cfg_exit_cut_loss_on_flip"] = st.checkbox(
            "Also Cut Losing Trades on Confirmed Flip",
            value=bool(st.session_state.get("cfg_exit_cut_loss_on_flip", False)),
            key=f"{prefix}_exit_cut",
        )
        if st.button("Sync Price Action Rules", width="stretch", key=f"{prefix}_sync_pa"):
            try:
                push_mode_settings(bridge_url, bridge_secret, st.session_state["cfg_symbols"], req_timeout)
                st.success("Price Action rules synced to bridge")
            except Exception as exc:
                st.error(f"Sync failed: {exc}")

    with st.popover("🎯 Manual Order / Close All", width="stretch"):
        cur_payload_m = st.session_state.get("last_payload") or {}
        cur_telem_m = cur_payload_m.get("symbol_telemetry") or {}
        broker_syms_m = cur_payload_m.get("available_broker_symbols") or []
        manual_choices = list(
            dict.fromkeys(list(cur_telem_m.keys()) + ALL_ALERT_SYMBOLS + list(broker_syms_m[:60]))
        )
        order_sym = st.selectbox("Pair / Symbol", options=manual_choices, index=0, key=f"{prefix}_ord_sym")
        cur_bal_m = float(cur_payload_m.get("balance") or 0.0)
        sym_info_m = cur_telem_m.get(order_sym) or {}
        rec_lot_m, rec_tier_m = recommend_lot_size(cur_bal_m, order_sym, sym_info_m)
        st.caption(f"Recommended Lot for {order_sym}: **{rec_lot_m}** ({rec_tier_m})")
        default_side_idx = 0 if "BOOM" in order_sym.upper() else (1 if "CRASH" in order_sym.upper() else 0)
        order_side = st.radio("Side", ["BUY", "SELL"], index=default_side_idx, horizontal=True, key=f"{prefix}_ord_side")
        if sym_info_m:
            m_eq, m_note = evaluate_price_action_entry(sym_info_m, order_side)
            if m_eq in BLOCKED_ENTRY_QUALITIES:
                st.warning(f"Manual override check: `{m_eq}` — {m_note}")
            else:
                st.caption(f"Entry Check: `{m_eq}` — {m_note}")
        default_lot_val = (
            rec_lot_m
            if cur_bal_m > 0
            else (
                float(st.session_state["cfg_fx_lot"])
                if not is_boom_crash_symbol(order_sym)
                else float(st.session_state["cfg_lot"])
            )
        )
        order_lot = st.number_input("Lot", min_value=0.01, max_value=10.0, value=float(default_lot_val), step=0.01, key=f"{prefix}_ord_lot")
        if st.button("🚀 Place Order @ Action Px", width="stretch", key=f"{prefix}_place_ord"):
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
        if st.button("🛑 Close All Bot Trades", width="stretch", key=f"{prefix}_close_all"):
            try:
                r = requests.post(
                    f"{bridge_url.rstrip('/')}/close_all", json={"secret": bridge_secret}, timeout=req_timeout
                )
                st.warning(r.json().get("message", "Close all submitted"))
            except Exception as exc:
                st.error(f"Close all error: {exc}")

    st.divider()
    st.session_state["cfg_auto_refresh"] = st.toggle(
        "🔄 Auto-Refresh (3s)", value=bool(st.session_state["cfg_auto_refresh"]), key=f"{prefix}_auto_ref"
    )


with st.sidebar:
    st.markdown("### 🎛️ Control Center")
    render_control_center("sb")


@st.fragment(run_every=3 if st.session_state.get("cfg_auto_refresh") else None)
def render_live_dashboard():
    bridge_url = st.session_state["cfg_bridge_url"]
    bridge_secret = st.session_state["cfg_bridge_secret"]
    req_timeout = int(st.session_state["cfg_req_timeout"])

    freeze_table = bool(st.session_state.get("telem_freeze_table", False))
    try:
        if not (freeze_table and st.session_state.get("last_payload") is not None):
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
    balance_val = float(payload.get("balance") or 0.0)
    open_trades = payload.get("open_trades") or []
    telem = payload.get("symbol_telemetry") or {}
    live_active_syms = payload.get("active_symbols") or payload.get("picked_symbols") or st.session_state["cfg_symbols"]
    live_active_fx = payload.get("active_fx_symbols") or payload.get("picked_fx_symbols") or ["EURUSD", "GBPUSD", "GOLD"]

    maybe_send_automatic_signal_sms(telem, bridge_url, bridge_secret, req_timeout, balance_usd=balance_val)

    for w in (payload.get("exit_warnings") or [])[-3:]:
        if isinstance(w, dict) and w.get("message"):
            st.warning(w["message"])

    market_status = get_market_status()
    active_broker_lbl = payload.get("active_broker") or st.session_state.get("login_broker", "DERIV")
    active_server_lbl = payload.get("active_server") or ""
    last_sync_lbl = st.session_state.get("last_sync_time") or "pending"
    sync_ts = float(st.session_state.get("last_sync_ts") or 0.0)
    sync_age_txt = f" ({max(0, int(datetime.now().timestamp() - sync_ts))}s ago)" if sync_ts > 0 else ""
    exec_reason_lbl = str(payload.get("last_auto_exec_reason") or "IDLE")
    allowed_lock = payload.get("allowed_symbols") if isinstance(payload.get("allowed_symbols"), list) else st.session_state.get("cfg_allowed_symbols", [])
    lock_lbl = f"Lock: {', '.join(allowed_lock)}" if allowed_lock else "Lock: ALL"

    st.markdown("## ⚡ Live Market Telemetry & Action Signals")
    st.caption(
        f"Active Broker: **{active_broker_lbl}**"
        + (f" · Server: `{active_server_lbl}`" if active_server_lbl else "")
        + f" · Scanned Pairs: **{len(telem)}** · Synced: `{last_sync_lbl}`{sync_age_txt} · **{market_status['badge_text']}**"
        + f" · Exec: `{exec_reason_lbl}` · `{lock_lbl}`"
        + (" · **Table Frozen**" if freeze_table else "")
    )

    top_c1, top_c2, top_c3, top_c4 = st.columns([2.1, 1.8, 1.7, 4.4])
    with top_c1:
        if st.button("🎛️ Control Center Drawer", width="stretch", key="top_drawer_btn"):
            st.session_state["show_top_controls"] = not st.session_state.get("show_top_controls", False)
    with top_c2:
        if st.button("🔄 Force Sync Now", width="stretch", key="top_sync_btn"):
            try:
                fetch_status(
                    bridge_url,
                    bridge_secret,
                    st.session_state["cfg_symbols"],
                    st.session_state["cfg_use_schedule"],
                    req_timeout,
                    force_hydrate=True,
                )
                st.toast("Synced with MT5 bridge")
            except Exception as exc:
                st.error(f"Sync failed: {exc}")
    with top_c3:
        st.session_state["telem_freeze_table"] = st.toggle(
            "📌 Freeze Table",
            value=freeze_table,
            key="telem_freeze_toggle",
        )
    with top_c4:
        st.caption("Tip: Pin Freeze Table while scrolling right across S/R & HTF columns.")

    if st.session_state.get("show_top_controls"):
        with st.container(border=True):
            st.markdown("### 🎛️ Control Center (Drawer)")
            render_control_center("top")

    weekend_scope = "Weekend Active"
    bc_scope = "Boom & Crash"
    scope_options = ["All Markets", weekend_scope, bc_scope, market_status["forex_label"]]
    if market_status["forex_closed"] and not st.session_state.get("telem_scope_user_set"):
        st.session_state["telem_filter"] = weekend_scope
    cur_filter = st.session_state.get("telem_filter", "All Markets")
    if cur_filter == "Weekend Active (Boom/Crash/Vol)":
        cur_filter = weekend_scope
    elif cur_filter == "Boom & Crash (M1)":
        cur_filter = bc_scope
    elif cur_filter == "Major Forex & GOLD (H1)":
        cur_filter = market_status["forex_label"]
    if cur_filter not in scope_options:
        cur_filter = "All Markets"

    f_col1, f_col2, f_col3, f_col4 = st.columns([3.4, 1.35, 1.15, 1.8])
    with f_col1:
        picked_scope = st.radio(
            "Market Scope",
            options=scope_options,
            index=scope_options.index(cur_filter),
            horizontal=True,
            key="telem_scope_radio",
        )
        if picked_scope != cur_filter:
            st.session_state["telem_scope_user_set"] = True
        st.session_state["telem_filter"] = (
            "Major Forex & GOLD (H1)" if picked_scope.startswith("Major Forex & GOLD") else picked_scope
        )
    with f_col2:
        st.session_state["telem_actionable_only"] = st.toggle(
            "⚡ Actionable / HOLD",
            value=bool(st.session_state.get("telem_actionable_only", False)),
            key="telem_act_toggle",
        )
    with f_col3:
        st.session_state["telem_full_cols"] = st.toggle(
            "📊 Full S/R & HTF",
            value=bool(st.session_state.get("telem_full_cols", False)),
            key="telem_full_cols_toggle",
        )
    with f_col4:
        st.session_state["telem_search"] = st.text_input(
            "Search Telemetry",
            value=st.session_state.get("telem_search", ""),
            placeholder="Filter by symbol, Step, Volatility, BOS...",
            key="telem_search_box",
        )

    telem_keys = list(telem.keys()) if telem else ALL_ALERT_SYMBOLS

    if not telem:
        st.info("Waiting for live instrument telemetry from MT5 bridge...")
    else:
        rows = []
        active_set = set(clean_bc_list(live_active_syms)) | set(live_active_fx)
        allowed_set = {str(s).strip().upper() for s in (allowed_lock or []) if str(s).strip()}
        search_q = (st.session_state.get("telem_search") or "").strip().lower()
        actionable_only = bool(st.session_state.get("telem_actionable_only", False))
        show_full_cols = bool(st.session_state.get("telem_full_cols", False))
        active_filter = st.session_state["telem_filter"]

        for sym, info in telem.items():
            if not isinstance(info, dict):
                continue
            is_bc = is_boom_crash_symbol(sym, info)
            is_synth = is_weekend_synthetic_symbol(sym, info)
            if active_filter == weekend_scope and not is_synth:
                continue
            if active_filter == bc_scope and not is_bc:
                continue
            if active_filter == "Major Forex & GOLD (H1)" and is_synth:
                continue

            action_val, gate_badge, eligible_exec = resolve_signal_state(info)
            gate_reason = str(info.get("gate_reason") or "").strip().upper()

            if actionable_only and not (
                eligible_exec
                or action_val in ACTIONABLE_OR_HOLD
                or action_val.startswith("HOLD ")
                or action_val == "READY (NO SIDE)"
            ):
                continue

            candle_val = info.get("candle_pattern", "-")
            bos_val = info.get("bos", "NONE")
            fakeout_val = info.get("fakeout", "NONE")
            weakness_val = info.get("weakness", "NONE")
            align_val = info.get("htf_align_status", "-")
            stars_num, stars_lbl = format_star_rating(info)
            entry_q, entry_note = evaluate_price_action_entry(info, action_val)
            gate_reason_norm = str(gate_reason or "").strip().upper()
            gate_badge_norm = str(gate_badge or "").strip().upper()
            is_exec_ready = (
                bool(info.get("execution_eligible"))
                or gate_reason_norm == "EXEC_READY"
                or gate_badge_norm in {"EXEC READY", "EXEC_READY"}
            )
            has_guard_block = (
                "TIGHT_S1" in gate_reason_norm
                or "TIGHT_R1" in gate_reason_norm
                or "TIGHT_SR" in gate_reason_norm
                or "WEAK_SUPPORT" in gate_reason_norm
                or "WEAK_RESISTANCE" in gate_reason_norm
                or "WEAK_CANDLE" in gate_reason_norm
                or "SL_TOO_WIDE" in gate_reason_norm
            )
            if has_guard_block:
                entry_q = "GUARDED"
            elif is_exec_ready:
                entry_q = "EXEC_READY"

            if search_q:
                haystack = (
                    f"{sym} {action_val} {gate_badge} {gate_reason} {entry_q} {entry_note} "
                    f"{stars_lbl} {candle_val} {bos_val} {fakeout_val} {weakness_val} {align_val}"
                ).lower()
                if search_q not in haystack:
                    continue
            sr_badge, sr_line = format_sr_table_cells(info)
            rec_lot_val, _ = recommend_lot_size(balance_val, sym, info)
            score_val = int(info.get("spike_score", 0) or 0)
            is_locked_sym = sym.upper() in allowed_set
            priority_badge = ("🔒" if is_locked_sym else "") + ("⭐" if sym in active_set else "")
            row = {
                "_stars": stars_num,
                "Priority": priority_badge or "",
                "Symbol": sym,
                "Action": action_val,
                "Gate": gate_badge,
                "Entry Q": entry_q,
                "Rating": stars_lbl,
                "TF": info.get("entry_tf", "M1" if is_bc else "H1"),
                "Score": score_val,
                "Rec Lot": rec_lot_val,
                "Entry": str(info.get("action_price", info.get("rec_entry", "-"))),
                "SL": f"{info.get('rec_sl_price', '-')} (-{info.get('sl_pips', 0)}p)",
                "TP 1": f"{info.get('rec_tp1_price', '-')} (+{info.get('tp1_pips', 0)}p)",
                "Gate Reason": gate_reason or "-",
            }
            if show_full_cols:
                row.update(
                    {
                        "TP 2": f"{info.get('rec_tp2_price', '-')} (+{info.get('tp2_pips', 0)}p)",
                        "Candle": candle_val,
                        "BOS": bos_val,
                        "Sweep": fakeout_val,
                        "Weakness": weakness_val,
                        "Alignment": align_val,
                        "S/R Strength": sr_badge,
                        "S/R Levels": sr_line,
                        "Confidence": normalize_confidence_str(info.get("confidence", "-"), fallback_score=score_val),
                    }
                )
            rows.append(row)

        if rows:
            df_telem = pd.DataFrame(rows)

            def _act_rank(a: str) -> int:
                if a in ("BUY", "SELL"):
                    return 0
                if a.startswith("HOLD ") or a == "READY (NO SIDE)":
                    return 1
                return 2

            df_telem["_act_rank"] = df_telem["Action"].map(_act_rank)
            df_telem = (
                df_telem.sort_values(
                    by=["_stars", "_act_rank", "Score", "Symbol"],
                    ascending=[False, True, False, True],
                    kind="mergesort",
                )
                .drop(columns=["_stars", "_act_rank"])
                .reset_index(drop=True)
            )

            col_cfg = {
                "Priority": st.column_config.TextColumn("⭐", width="small"),
                "Symbol": st.column_config.TextColumn("Symbol", width="medium"),
                "Action": st.column_config.TextColumn("Action", width="medium"),
                "Gate": st.column_config.TextColumn("Gate", width="medium"),
                "Entry Q": st.column_config.TextColumn("Entry Q", width="small"),
                "Rating": st.column_config.TextColumn("Rating", width="small"),
                "TF": st.column_config.TextColumn("TF", width="small"),
                "Score": st.column_config.NumberColumn("Score", width="small"),
                "Rec Lot": st.column_config.NumberColumn("Rec Lot", format="%.2f", width="small"),
                "Entry": st.column_config.TextColumn("Entry", width="medium"),
                "SL": st.column_config.TextColumn("SL", width="medium"),
                "TP 1": st.column_config.TextColumn("TP 1", width="medium"),
                "Gate Reason": st.column_config.TextColumn("Gate Reason", width="large"),
            }
            if show_full_cols:
                col_cfg.update(
                    {
                        "TP 2": st.column_config.TextColumn("TP 2", width="medium"),
                        "Candle": st.column_config.TextColumn("Candle", width="medium"),
                        "BOS": st.column_config.TextColumn("BOS", width="small"),
                        "Sweep": st.column_config.TextColumn("Sweep", width="medium"),
                        "Weakness": st.column_config.TextColumn("Weakness", width="medium"),
                        "Alignment": st.column_config.TextColumn("Alignment", width="medium"),
                        "S/R Strength": st.column_config.TextColumn("S/R Strength", width="medium"),
                        "S/R Levels": st.column_config.TextColumn("S/R Levels", width="large"),
                        "Confidence": st.column_config.TextColumn("Confidence", width="medium"),
                    }
                )
            render_safe_dataframe(
                df_telem,
                key="live_telemetry_table",
                width="stretch",
                hide_index=True,
                column_config=col_cfg,
            )
        else:
            st.info("No instruments match the active filter.")

        st.markdown('<div class="tool-slot">', unsafe_allow_html=True)
        if st.button("📏 Pips Breakdown & Swing Structure", width="stretch"):
            st.session_state["show_pips_section"] = not st.session_state["show_pips_section"]
        if st.session_state["show_pips_section"]:
            with st.container(border=True):
                pips_idx = (
                    telem_keys.index(st.session_state["selected_pips_symbol"])
                    if st.session_state.get("selected_pips_symbol") in telem_keys
                    else 0
                )
                sel_pips_sym = st.selectbox(
                    "Instrument for Pips Breakdown",
                    options=telem_keys,
                    index=pips_idx,
                    key="pips_breakdown_selector",
                )
                st.session_state["selected_pips_symbol"] = sel_pips_sym
                render_pips_breakdown_panel(sel_pips_sym, telem.get(sel_pips_sym) or {}, balance_usd=balance_val)
        st.markdown("</div>", unsafe_allow_html=True)

        st.markdown('<div class="tool-slot">', unsafe_allow_html=True)
        if st.button("📊 Support & Resistance Lines (MTF)", width="stretch"):
            st.session_state["show_sr_section"] = not st.session_state["show_sr_section"]
        if st.session_state["show_sr_section"]:
            with st.container(border=True):
                sr_sel_c1, sr_sel_c2 = st.columns([2, 2])
                with sr_sel_c1:
                    sr_idx = (
                        telem_keys.index(st.session_state["selected_sr_symbol"])
                        if st.session_state.get("selected_sr_symbol") in telem_keys
                        else 0
                    )
                    sel_sr_sym = st.selectbox(
                        "Instrument for S/R Lines",
                        options=telem_keys,
                        index=sr_idx,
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
    if st.button("📣 Send Signals (WhatsApp, SMS, Telegram, Email & TikTok)", width="stretch"):
        st.session_state["show_alert_section"] = not st.session_state["show_alert_section"]
    if st.session_state["show_alert_section"]:
        with st.container(border=True):
            alert_sym_options = list(dict.fromkeys(list(telem.keys()) + ALL_ALERT_SYMBOLS))
            ac1, ac2 = st.columns([2, 2])
            with ac1:
                alert_symbol = st.selectbox("Signal Symbol", options=alert_sym_options, index=0)
            with ac2:
                ch_idx = (
                    ALERT_CHANNELS.index(st.session_state["alert_channel_selected"])
                    if st.session_state["alert_channel_selected"] in ALERT_CHANNELS
                    else 0
                )
                alert_channel = st.selectbox("Channel", options=ALERT_CHANNELS, index=ch_idx)
                st.session_state["alert_channel_selected"] = alert_channel

            st.session_state["alert_phones_raw"] = st.text_area(
                "Phone Numbers (for WhatsApp & SMS — comma, space, or newline separated)",
                value=st.session_state["alert_phones_raw"],
                height=75,
                placeholder="+255712345678, +255754321098",
            )
            phones_file = st.file_uploader("Or Upload Phone List (.csv / .txt)", type=["csv", "txt"])
            parsed_phones = parse_phone_numbers(st.session_state["alert_phones_raw"], phones_file)

            st.session_state["alert_emails_raw"] = st.text_input(
                "Email Recipients (for Email / ALL_IN_ONE)",
                value=st.session_state["alert_emails_raw"],
                placeholder="trader1@example.com, trader2@example.com",
            )
            parsed_emails = parse_emails(st.session_state["alert_emails_raw"])

            st.session_state["alert_tiktok_targets_raw"] = st.text_input(
                "TikTok Audience / Campaign Labels (optional)",
                value=st.session_state["alert_tiktok_targets_raw"],
                placeholder="vip_boom_crash_group",
            )
            parsed_tiktok = parse_list_items(st.session_state["alert_tiktok_targets_raw"])

            st.session_state["include_welcome_cta"] = st.checkbox(
                "Include Welcome & Reply Invitation ('Send back your reply right here')",
                value=bool(st.session_state["include_welcome_cta"]),
            )

            info_for_sym = telem.get(alert_symbol) or {}
            default_msg = build_default_alert_message(
                alert_symbol, info_for_sym, include_cta=st.session_state["include_welcome_cta"], balance_usd=balance_val
            )
            custom_msg = st.text_area("Message Preview / Custom Text", value=default_msg, height=160)

            with st.expander("⚙️ Channel Gateways (Make Webhook, WhatsApp, Africa's Talking SMS, HTTP SMS, Telegram, Email, TikTok)"):
                st.session_state["alert_webhook_url"] = st.text_input(
                    "Make / Zapier / Custom Webhook URL", value=st.session_state["alert_webhook_url"]
                )
                st.session_state["wa_gateway_url"] = st.text_input(
                    "Direct WhatsApp Gateway URL (optional)", value=st.session_state["wa_gateway_url"]
                )
                st.session_state["wa_gateway_token"] = st.text_input(
                    "Direct WhatsApp Gateway Token (optional)", value=st.session_state["wa_gateway_token"], type="password"
                )
                st.session_state["alert_wa_token"] = st.text_input(
                    "Meta WhatsApp Cloud Token (optional)", value=st.session_state["alert_wa_token"], type="password"
                )
                st.session_state["alert_wa_phone_id"] = st.text_input(
                    "Meta WhatsApp Phone Number ID (optional)", value=st.session_state["alert_wa_phone_id"]
                )
                st.divider()
                st.markdown("**Africa's Talking SMS (`sms_alert.py`)**")
                st.session_state["at_use_sandbox"] = st.toggle(
                    "Use Africa's Talking Sandbox (OFF = Live SMS)",
                    value=bool(st.session_state.get("at_use_sandbox", True)),
                )
                st.session_state["at_username"] = st.text_input(
                    "AT Username (use 'sandbox' for sandbox, or your live AT app username)",
                    value=st.session_state.get("at_username", "sandbox"),
                )
                st.session_state["at_api_key"] = st.text_input(
                    "AT API Key (or set AT_API_KEY in .env)",
                    value=st.session_state.get("at_api_key", ""),
                    type="password",
                )
                st.session_state["at_sender_id"] = st.text_input(
                    "AT Sender ID (live only, optional)",
                    value=st.session_state.get("at_sender_id", ""),
                )

                t_col1, t_col2 = st.columns([2, 1])
                with t_col1:
                    test_sms_phone = st.text_input(
                        "Test SMS Recipient Phone (E.164)",
                        value=parsed_phones[0] if parsed_phones else "+255713633111",
                        key="at_test_phone_input",
                    )
                with t_col2:
                    st.markdown("<br>", unsafe_allow_html=True)
                    if st.button("🧪 Send Test SMS Now", key="at_send_test_btn", width="stretch"):
                        test_txt = f"Malika Action Price Edge test alert ({'Sandbox' if st.session_state.get('at_use_sandbox', True) else 'Live'})"
                        ok_t, det_t = send_africastalking_sms_alert(test_sms_phone.strip(), test_txt)
                        st.session_state["last_sms_test"] = {
                            "time": datetime.now().strftime("%H:%M:%S"),
                            "phone": test_sms_phone.strip(),
                            "ok": ok_t,
                            "detail": det_t,
                        }
                        if ok_t and not st.session_state.get("at_use_sandbox", True):
                            st.session_state["sms_live_verified"] = True

                last_test = st.session_state.get("last_sms_test")
                if last_test:
                    if last_test["ok"]:
                        st.success(f"[{last_test['time']}] Test SMS to {last_test['phone']} -> {last_test['detail']}")
                    else:
                        st.error(f"[{last_test['time']}] Test SMS to {last_test['phone']} -> {last_test['detail']}")

                st.session_state["auto_sms_alerts_enabled"] = st.toggle(
                    "⚡ Auto-Send SMS/Alert When New BUY/SELL Signal Appears",
                    value=bool(st.session_state.get("auto_sms_alerts_enabled", False)),
                )
                auto_ch_opts = ["SMS_ONLY", "WHATSAPP_ONLY", "ALL_IN_ONE", "TELEGRAM"]
                cur_auto_ch = st.session_state.get("auto_sms_channel", "SMS_ONLY")
                st.session_state["auto_sms_channel"] = st.selectbox(
                    "Auto-Alert Channel",
                    options=auto_ch_opts,
                    index=auto_ch_opts.index(cur_auto_ch) if cur_auto_ch in auto_ch_opts else 0,
                )
                last_auto = st.session_state.get("last_auto_sms_status")
                if last_auto:
                    st.caption(
                        f"Last Auto-Alert [{last_auto['time']}]: {last_auto['symbol']} {last_auto['action']} "
                        f"({'OK' if last_auto['ok'] else 'CHECK'}) — {last_auto['summary']}"
                    )

                st.divider()
                st.session_state["sms_http_url"] = st.text_input(
                    "Fallback HTTP SMS Gateway URL (optional)", value=st.session_state["sms_http_url"]
                )
                st.session_state["sms_http_method"] = st.selectbox(
                    "HTTP SMS Method", ["POST", "GET"], index=0 if st.session_state["sms_http_method"] == "POST" else 1
                )
                st.session_state["sms_http_api_key"] = st.text_input(
                    "HTTP SMS API Key / Token (optional)", value=st.session_state["sms_http_api_key"], type="password"
                )
                st.session_state["sms_http_sender_id"] = st.text_input(
                    "SMS Sender ID", value=st.session_state["sms_http_sender_id"]
                )
                st.divider()
                st.session_state["tg_bot_token"] = st.text_input(
                    "Telegram Bot Token", value=st.session_state["tg_bot_token"], type="password"
                )
                st.session_state["tg_chat_ids_raw"] = st.text_input(
                    "Telegram Chat IDs (comma separated)", value=st.session_state["tg_chat_ids_raw"]
                )
                st.session_state["admin_notify_chat_id"] = st.text_input(
                    "Your Admin Telegram Chat ID (for 'Needs Your Feed' alerts)", value=st.session_state["admin_notify_chat_id"]
                )
                st.divider()
                st.session_state["smtp_host"] = st.text_input("SMTP Host", value=st.session_state["smtp_host"])
                st.session_state["smtp_port"] = st.number_input("SMTP Port", value=int(st.session_state["smtp_port"]), step=1)
                st.session_state["smtp_user"] = st.text_input("SMTP Username", value=st.session_state["smtp_user"])
                st.session_state["smtp_pass"] = st.text_input("SMTP Password", value=st.session_state["smtp_pass"], type="password")
                st.session_state["smtp_from"] = st.text_input("From Email", value=st.session_state["smtp_from"])
                st.session_state["smtp_use_tls"] = st.checkbox("Use STARTTLS", value=bool(st.session_state["smtp_use_tls"]))
                st.divider()
                st.session_state["tiktok_endpoint_url"] = st.text_input(
                    "TikTok Webhook / API Endpoint (optional)", value=st.session_state["tiktok_endpoint_url"]
                )
                st.session_state["tiktok_access_token"] = st.text_input(
                    "TikTok Access Token (optional)", value=st.session_state["tiktok_access_token"], type="password"
                )

            total_targets = len(parsed_phones) + len(parsed_emails) + len(parsed_tiktok)
            if st.button(f"🚀 Send Alert ({total_targets} recipient(s))", width="stretch"):
                dispatch_bulk_pips_alert(
                    bridge_url=bridge_url,
                    bridge_secret=bridge_secret,
                    symbol=alert_symbol,
                    channel=alert_channel,
                    phones=parsed_phones,
                    custom_message=custom_msg,
                    telem_info=info_for_sym,
                    timeout=max(req_timeout, 15),
                    webhook_url=st.session_state["alert_webhook_url"],
                    wa_token=st.session_state["alert_wa_token"],
                    wa_phone_id=st.session_state["alert_wa_phone_id"],
                    emails=parsed_emails,
                    tiktok_targets=parsed_tiktok,
                    include_cta=st.session_state["include_welcome_cta"],
                    balance_usd=balance_val,
                )

            render_alert_feedback(st.session_state.get("last_alert_response"))
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="tool-slot">', unsafe_allow_html=True)
    if st.button("💬 Communication & Malika Chat (Reply / Feed)", width="stretch"):
        st.session_state["show_comm_chat_section"] = not st.session_state["show_comm_chat_section"]
    if st.session_state["show_comm_chat_section"]:
        with st.container(border=True):
            st.markdown("#### 💬 Central Chat Inbox & Reply Feeder")
            st.caption(
                "Customers reply via WhatsApp, SMS, Telegram, Email, or TikTok. Simple replies get an instant welcome/auto response; "
                "questions or custom messages send a 'please wait while I check' note, alert you, and wait here for your feed."
            )

            with st.expander("⚙️ Auto-Reply & Notification Rules"):
                st.session_state["reply_dispatch_webhook_url"] = st.text_input(
                    "Outgoing Reply Webhook URL (defaults to Make webhook if blank)",
                    value=st.session_state["reply_dispatch_webhook_url"],
                )
                st.session_state["chat_auto_keywords_raw"] = st.text_input(
                    "Instant Auto-Reply Keywords (comma separated)",
                    value=st.session_state["chat_auto_keywords_raw"],
                )
                st.session_state["chat_auto_max_len"] = st.slider(
                    "Max Message Length for Instant Auto-Reply", 20, 200, int(st.session_state["chat_auto_max_len"])
                )
                st.session_state["chat_auto_reply_template"] = st.text_area(
                    "Instant Auto-Reply Message", value=st.session_state["chat_auto_reply_template"], height=70
                )
                st.session_state["chat_wait_reply_template"] = st.text_area(
                    "'Please Wait While I Check' Message (when your feed is needed)",
                    value=st.session_state["chat_wait_reply_template"],
                    height=70,
                )

            with st.form("simulate_incoming_chat_form", clear_on_submit=True):
                st.markdown("**Log / Simulate Incoming Customer Reply**")
                ic1, ic2 = st.columns([2, 1])
                with ic1:
                    inc_customer = st.text_input("Customer Phone / Handle / Email", placeholder="+255712345678 or @trader")
                with ic2:
                    inc_channel = st.selectbox("From Channel", ["WHATSAPP", "SMS", "TELEGRAM", "EMAIL", "TIKTOK"])
                inc_msg = st.text_area("Customer Message", placeholder="e.g. 'interested' OR 'What is the lot size for Boom 500?'", height=70)
                if st.form_submit_button("📥 Process Incoming Message"):
                    if inc_customer.strip() and inc_msg.strip():
                        out_t = process_incoming_customer_chat(
                            inc_customer.strip(), inc_channel, inc_msg.strip(), max(req_timeout, 10)
                        )
                        if out_t["status"] == "NEEDS_YOUR_FEED":
                            st.warning("Sent 'please wait' reply and flagged this thread as NEEDS YOUR FEED below.")
                        else:
                            st.success("Sent instant welcome/auto reply.")
                    else:
                        st.error("Enter both customer contact and message.")

            st.divider()
            st.markdown("**Customer Threads**")
            threads = st.session_state.get("chat_threads") or []
            if not threads:
                st.info("No customer messages yet.")
            else:
                for idx, th in enumerate(threads):
                    badge = "🔴 NEEDS YOUR FEED" if th.get("status") == "NEEDS_YOUR_FEED" else "🟢 REPLIED"
                    with st.container(border=True):
                        st.markdown(
                            f"**{badge}** · **{th.get('customer')}** via `{th.get('channel')}` · *`{th.get('updated_at')}`*"
                        )
                        st.markdown(f"**Customer:** {th.get('customer_msg')}")
                        st.markdown(f"**Bot Reply:** {th.get('bot_reply')}")
                        if th.get("your_feed"):
                            st.success(f"**Your Fed Reply:** {th.get('your_feed')}")

                        feed_val = st.text_input(
                            "Your Reply / Feed to Send Now",
                            value=th.get("your_feed", ""),
                            key=f"feed_input_{th.get('id', idx)}",
                            placeholder="Type your exact answer to send to this customer...",
                        )
                        if st.button("📤 Send My Fed Reply", key=f"send_feed_btn_{th.get('id', idx)}"):
                            if feed_val.strip():
                                r_url = (
                                    st.session_state.get("reply_dispatch_webhook_url")
                                    or st.session_state.get("alert_webhook_url")
                                    or ""
                                ).strip()
                                sent_ok = False
                                sent_info = "Saved locally"
                                if r_url:
                                    sent_ok, sent_info = send_make_webhook_alert(
                                        r_url,
                                        f"{th.get('channel')}_HUMAN_FEED",
                                        th.get("customer", ""),
                                        "MALIKA_CHAT_FEED",
                                        feed_val.strip(),
                                        max(req_timeout, 10),
                                    )
                                elif th.get("channel") == "TELEGRAM" and st.session_state.get("tg_bot_token"):
                                    sent_ok, sent_info = send_telegram_alert(
                                        st.session_state["tg_bot_token"],
                                        th.get("customer", ""),
                                        feed_val.strip(),
                                        max(req_timeout, 10),
                                    )
                                th["your_feed"] = feed_val.strip()
                                th["status"] = "REPLIED_BY_YOU"
                                th["updated_at"] = datetime.now().strftime("%H:%M:%S")
                                if sent_ok:
                                    st.success(f"Fed reply sent ({sent_info}).")
                                else:
                                    st.info(f"Reply saved ({sent_info}).")
                            else:
                                st.warning("Type a reply before sending.")

            render_sms_pips_and_chat_panel(bridge_secret, symbol_options=list(dict.fromkeys(list(telem.keys()) + ALL_ALERT_SYMBOLS)))
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="tool-slot">', unsafe_allow_html=True)
    if st.button("📂 Open Positions", width="stretch"):
        st.session_state["show_positions_section"] = not st.session_state["show_positions_section"]
    if st.session_state["show_positions_section"]:
        with st.container(border=True):
            st.markdown("#### 📂 Open MT5 Positions")
            if open_trades:
                render_safe_dataframe(pd.DataFrame(open_trades), width="stretch", hide_index=True)
                tickets = [
                    int(t["Ticket"])
                    for t in open_trades
                    if isinstance(t, dict) and t.get("Ticket") is not None
                ]
                if tickets:
                    c_cl1, c_cl2 = st.columns([2, 1])
                    with c_cl1:
                        sel_ticket = st.selectbox("Select Position Ticket to Close", options=tickets)
                    with c_cl2:
                        st.markdown("<br>", unsafe_allow_html=True)
                        if st.button("❌ Close Selected", width="stretch"):
                            try:
                                r = requests.post(
                                    f"{bridge_url.rstrip('/')}/close",
                                    json={"secret": bridge_secret, "ticket": int(sel_ticket)},
                                    timeout=req_timeout,
                                )
                                st.info(r.json().get("message", "Close submitted"))
                            except Exception as exc:
                                st.error(f"Close failed: {exc}")
            else:
                st.caption("No open trades right now.")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="tool-slot">', unsafe_allow_html=True)
    if st.button("📜 Activity Logs & Closed Trade Ledger", width="stretch"):
        st.session_state["show_logs_ledger_section"] = not st.session_state["show_logs_ledger_section"]
    if st.session_state["show_logs_ledger_section"]:
        with st.container(border=True):
            st.markdown("#### 📜 Activity & Execution Logs")
            logs = payload.get("signal_logs") or []
            if logs:
                st.code("\n".join(logs[:30]), language="text")
            else:
                st.caption("No recent log entries.")

            st.divider()
            st.markdown("#### 📒 Closed Trade Ledger")
            ledger_rows = payload.get("trade_ledger") or []
            st.session_state["today_ledger_only"] = st.checkbox(
                "Show Today Only", value=bool(st.session_state["today_ledger_only"])
            )
            if ledger_rows:
                df_led = pd.DataFrame(ledger_rows)
                if st.session_state["today_ledger_only"]:
                    today_str = datetime.now().strftime("%Y-%m-%d")
                    df_led = df_led[df_led.apply(lambda r: extract_row_date_str(r.to_dict()) == today_str, axis=1)]
                if not df_led.empty:
                    render_safe_dataframe(df_led, width="stretch", hide_index=True)
                else:
                    st.caption("No closed trades recorded for today.")
            else:
                st.caption("No closed trades in journal yet.")
    st.markdown("</div>", unsafe_allow_html=True)


render_live_dashboard()
