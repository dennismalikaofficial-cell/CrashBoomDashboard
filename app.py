from datetime import datetime, timedelta
import re
import smtplib
from email.message import EmailMessage
import pandas as pd
import requests
import streamlit as st

BRIDGE_URL_DEFAULT = "http://127.0.0.1:8000"
BRIDGE_SECRET_DEFAULT = "dennis_secret_998877"

# Paste your Make outbound signal webhook URL here
DEFAULT_MAKE_WEBHOOK_URL = "https://hook.eu1.make.com/btqfgq3ftenrz9tcom95s4mu..."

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
ALERT_CHANNELS = ["ALL_IN_ONE", "WHATSAPP_ONLY", "SMS_ONLY", "TELEGRAM", "EMAIL", "TIKTOK"]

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
    "alert_emails_raw": "",
    "alert_tiktok_targets_raw": "",
    "alert_channel_selected": "ALL_IN_ONE",
    "alert_custom_msg": "",
    "include_welcome_cta": True,
    "alert_webhook_url": DEFAULT_MAKE_WEBHOOK_URL,
    "reply_dispatch_webhook_url": "",
    # WhatsApp gateway (non-Meta QR/API or Make route)
    "wa_gateway_url": "",
    "wa_gateway_token": "",
    # SMS Gateway (HTTP) config
    "sms_http_url": "",
    "sms_http_method": "POST",
    "sms_http_api_key": "",
    "sms_http_sender_id": "MalikaEdge",
    # Telegram Bot config (also great for instant "Feed Me" alerts to you)
    "tg_bot_token": "",
    "tg_chat_ids_raw": "",
    "admin_notify_chat_id": "",
    # Email (SMTP) config
    "smtp_host": "smtp.gmail.com",
    "smtp_port": 587,
    "smtp_user": "",
    "smtp_pass": "",
    "smtp_from": "",
    "smtp_use_tls": True,
    # TikTok endpoint / Make fallback
    "tiktok_endpoint_url": "",
    "tiktok_access_token": "",
    # Chat / Inbox state for Malika Machine + Human-in-the-loop
    "chat_threads": [
        {
            "id": "demo_1",
            "customer": "+255712000111",
            "channel": "WHATSAPP",
            "customer_msg": "Interested! How much is VIP and can I test Boom 1000 first?",
            "status": "NEEDS_YOUR_FEED",
            "bot_reply": "Thanks for messaging Malika Action Price Edge! Please wait a moment while I get the exact answer for you.",
            "your_feed": "",
            "updated_at": datetime.now().strftime("%H:%M:%S"),
        }
    ],
    # Dashboard UI state
    "selected_pips_symbol": "Boom 1000 Index",
    "selected_sr_symbol": "Boom 500 Index",
    "selected_sr_tf": "Combined MTF",
    "show_pips_section": False,
    "show_sr_section": False,
    "show_alert_section": True,
    "cfg_hydrated": False,
    "cfg_auto_mode": False,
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


def build_default_alert_message(symbol: str, info: dict, include_cta: bool = True) -> str:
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

    msg = (
        f"⚡ Malika Action Price Edge | {symbol} ({action})\n"
        f"Entry: {entry_px}\n"
        f"SL: {sl_px} (-{sl_pips} pips)\n"
        f"TP1: {tp1_px} (+{tp1_pips} pips)\n"
        f"TP2: {tp2_px} (+{tp2_pips} pips)\n"
        f"TP3: {tp3_px} (+{tp3_pips} pips)"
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


def fetch_status(bridge_url: str, bridge_secret: str, symbols: list[str], use_sched: bool, timeout: int, force_hydrate: bool = False):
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


def push_mode_settings(bridge_url: str, bridge_secret: str, active_symbols: list[str], timeout: int, force_repick: bool = False):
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
    wa_url: str,
    wa_token: str,
    webhook_fallback_url: str,
    phone: str,
    symbol: str,
    text: str,
    timeout: int,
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
    return False, "Missing WhatsApp gateway URL or Make webhook URL"


def send_sms_http_alert(
    sms_url: str,
    method: str,
    api_key: str,
    sender_id: str,
    phone: str,
    symbol: str,
    text: str,
    timeout: int,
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
    tiktok_url: str,
    tiktok_token: str,
    webhook_fallback_url: str,
    recipient_handle: str,
    symbol: str,
    text: str,
    timeout: int,
) -> tuple[bool, str]:
    target_url = (tiktok_url or "").strip() or (webhook_fallback_url or "").strip()
    if not target_url:
        return False, "Missing TikTok endpoint/webhook URL"
    headers = {"Content-Type": "application/json"}
    if (tiktok_token or "").strip():
        headers["Authorization"] = f"Bearer {tiktok_token.strip()}"

    payload = {
        "platform": "tiktok",
        "channel": "TIKTOK",
        "recipient": recipient_handle or "default_audience",
        "symbol": symbol,
        "message": text,
        "timestamp": datetime.now().isoformat(),
    }
    try:
        resp = requests.post(target_url, json=payload, headers=headers, timeout=timeout)
        if 200 <= resp.status_code < 300:
            mode_lbl = "TikTok endpoint" if (tiktok_url or "").strip() else "Make webhook (TikTok route)"
            return True, f"Sent via {mode_lbl} ({resp.status_code})"
        return False, f"TikTok route status {resp.status_code}: {resp.text[:160]}"
    except Exception as exc:
        return False, f"TikTok route error: {exc}"


def send_make_webhook_alert(
    webhook_url: str,
    channel: str,
    target: str,
    symbol: str,
    text: str,
    timeout: int,
) -> tuple[bool, str]:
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


def notify_admin_needs_feed(customer: str, channel: str, customer_msg: str, bot_reply: str, timeout: int):
    summary = (
        f"🚨 MALIKA CHAT NEEDS YOUR FEED\n"
        f"Customer: {customer} ({channel})\n"
        f"They said: {customer_msg}\n"
        f"Auto-hold sent: {bot_reply}\n"
        f"Action: Open Malika Chat Inbox and type your reply to feed back."
    )
    admin_tg_id = (st.session_state.get("admin_notify_chat_id") or "").strip()
    tg_token = (st.session_state.get("tg_bot_token") or "").strip()
    if admin_tg_id and tg_token:
        send_telegram_alert(tg_token, admin_tg_id, summary, timeout)


def process_incoming_customer_chat(customer: str, channel: str, customer_msg: str, timeout: int) -> dict:
    txt = (customer_msg or "").strip()
    lower_txt = txt.lower()

    # Simple rule for instant auto-answer vs. holding for human feed
    instant_triggers = ("ping", "test", "hello", "hi", "signal", "signals", "yes", "interested")
    needs_human = not any(w in lower_txt for w in instant_triggers) or len(txt) > 55

    if needs_human:
        bot_reply = (
            "Welcome to Malika Action Price Edge! Please wait a moment while I check your message "
            "and prepare the exact reply for you."
        )
        status = "NEEDS_YOUR_FEED"
    else:
        bot_reply = (
            "Welcome to Malika Action Price Edge! We received your interest and are sending live signal tests. "
            "Ask any specific question here—if I need Dennis to confirm details, I will let you wait briefly."
        )
        status = "AUTO_ANSWERED"

    # Send holding/auto reply back to customer via configured route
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
    emails: list[str] | None = None,
    tiktok_targets: list[str] | None = None,
    include_cta: bool = True,
) -> dict:
    emails = emails or []
    tiktok_targets = tiktok_targets or []
    tg_chat_ids = parse_list_items(st.session_state.get("tg_chat_ids_raw", ""))

    msg_text = (custom_message or "").strip() or build_default_alert_message(symbol, telem_info or {}, include_cta=include_cta)
    if (custom_message or "").strip() and include_cta and "Malika Action Price Edge" not in msg_text:
        msg_text += "\n\nWelcome to Malika Action Price Edge! Test these signals & reply right here."

    per_phone_results = []
    sent_count = 0
    failed_count = 0

    def record_outcome(recipient_label: str, ch_name: str, ok: bool, detail: str):
        nonlocal sent_count, failed_count
        if ok:
            sent_count += 1
        else:
            failed_count += 1
        per_phone_results.append({"recipient": recipient_label, "channel": ch_name, "ok": ok, "detail": detail})

    # WhatsApp Only or All-in-One (for phone numbers)
    if channel in ("WHATSAPP_ONLY", "ALL_IN_ONE") and phones:
        for phone in phones:
            ok, detail = send_whatsapp_gateway_alert(
                wa_url=st.session_state.get("wa_gateway_url", ""),
                wa_token=st.session_state.get("wa_gateway_token", ""),
                webhook_fallback_url=webhook_url,
                phone=phone,
                symbol=symbol,
                text=msg_text,
                timeout=timeout,
            )
            record_outcome(phone, "WHATSAPP", ok, detail)

    # SMS Only or All-in-One (for phone numbers)
    if channel in ("SMS_ONLY", "ALL_IN_ONE") and phones:
        for phone in phones:
            one_ok = False
            one_detail = ""
            if st.session_state.get("sms_http_url", "").strip():
                one_ok, one_detail = send_sms_http_alert(
                    sms_url=st.session_state.get("sms_http_url", ""),
                    method=st.session_state.get("sms_http_method", "POST"),
                    api_key=st.session_state.get("sms_http_api_key", ""),
                    sender_id=st.session_state.get("sms_http_sender_id", "MalikaEdge"),
                    phone=phone,
                    symbol=symbol,
                    text=msg_text,
                    timeout=timeout,
                )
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
                        one_detail = data.get("error") or str(data.get("results") or "Bridge rejected")
                except Exception as exc:
                    one_detail = f"Bridge request error: {exc}"
            if not one_ok and webhook_url.strip():
                one_ok, one_detail = send_make_webhook_alert(webhook_url, "SMS", phone, symbol, msg_text, timeout)
            record_outcome(phone, "SMS", one_ok, one_detail)

    # Telegram (in TELEGRAM or ALL_IN_ONE)
    if channel in ("TELEGRAM", "ALL_IN_ONE") and tg_chat_ids:
        for cid in tg_chat_ids:
            ok, detail = send_telegram_alert(st.session_state.get("tg_bot_token", ""), cid, msg_text, timeout)
            if not ok and webhook_url.strip():
                ok, detail = send_make_webhook_alert(webhook_url, "TELEGRAM", cid, symbol, msg_text, timeout)
            record_outcome(cid, "TELEGRAM", ok, detail)

    # Email (in EMAIL or ALL_IN_ONE)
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
            record_outcome(addr, "EMAIL", ok, detail)

    # TikTok (in TIKTOK or ALL_IN_ONE)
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
            record_outcome(handle, "TIKTOK", ok, detail)

    total_attempts = sent_count + failed_count
    if total_attempts == 0:
        res_err = {
            "ok": False,
            "error": "No matching recipients/endpoints for the selected mode. Add numbers/emails/IDs or a Make webhook URL.",
            "symbol": symbol,
            "channel": channel,
            "total_phones": 0,
            "sent_count": 0,
            "failed_count": 0,
            "results": [],
        }
        st.session_state["last_alert_response"] = res_err
        return res_err

    res_out = {
        "ok": sent_count > 0 and failed_count == 0,
        "partial": sent_count > 0 and failed_count > 0,
        "error": "" if failed_count == 0 else f"Sent {sent_count}/{total_attempts} ({failed_count} failed).",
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


def render_alert_feedback(res_json: dict | None):
    if not res_json:
        return
    total_p = res_json.get("total_phones", 0)
    sent_p = res_json.get("sent_count", 0)
    if res_json.get("ok"):
        st.success(f"Sent {res_json.get('symbol', '')} [{res_json.get('channel', '')}] to {sent_p}/{total_p} target(s).")
    elif res_json.get("partial"):
        st.warning(res_json.get("error") or f"Partial delivery: {sent_p}/{total_p} sent.")
    else:
        st.error(res_json.get("error") or "Message delivery failed.")

    if res_json.get("message"):
        st.code(res_json["message"], language="text")

    results_list = res_json.get("results") or []
    if results_list:
        st.dataframe(pd.DataFrame(results_list[:100]), use_container_width=True, hide_index=True)


with st.sidebar:
    st.markdown("### Control Center")

    with st.popover("MT5 Login & Bridge", use_container_width=True):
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

    auto_spike_val = st.toggle("Auto Execution (B/C M1 + FX/GOLD H1)", value=bool(st.session_state["cfg_auto_mode"]))
    if auto_spike_val != bool(st.session_state["cfg_auto_mode"]):
        st.session_state["cfg_auto_mode"] = auto_spike_val
        try:
            push_mode_settings(bridge_url, bridge_secret, st.session_state["cfg_symbols"], req_timeout, force_repick=True)
            fetch_status(bridge_url, bridge_secret, st.session_state["cfg_symbols"], st.session_state["cfg_use_schedule"], req_timeout, force_hydrate=True)
        except Exception as exc:
            st.error(f"Toggle update failed: {exc}")

    with st.popover("WhatsApp, SMS & Chat Gateways", use_container_width=True):
        st.markdown("**WhatsApp Gateway (Non-Meta API / Make)**")
        st.session_state["wa_gateway_url"] = st.text_input(
            "WhatsApp API URL (optional)",
            value=st.session_state["wa_gateway_url"],
            placeholder="Leave blank to route via Make Webhook",
        )
        st.session_state["wa_gateway_token"] = st.text_input(
            "WhatsApp API Token", value=st.session_state["wa_gateway_token"], type="password"
        )

        st.divider()
        st.markdown("**Ordinary SMS Gateway (HTTP)**")
        st.session_state["sms_http_url"] = st.text_input(
            "SMS Gateway Endpoint URL", value=st.session_state["sms_http_url"], placeholder="https://api.sms-gateway.example/send"
        )
        st.session_state["sms_http_method"] = st.selectbox(
            "HTTP Method", ["POST", "GET"], index=0 if st.session_state["sms_http_method"] == "POST" else 1
        )
        st.session_state["sms_http_api_key"] = st.text_input(
            "SMS API Key / Token", value=st.session_state["sms_http_api_key"], type="password"
        )
        st.session_state["sms_http_sender_id"] = st.text_input(
            "Sender ID", value=st.session_state["sms_http_sender_id"]
        )

        st.divider()
        st.markdown("**Make Webhooks & 'Feed Me' Alerts**")
        st.session_state["alert_webhook_url"] = st.text_input(
            "Outbound Signal Make Webhook URL", value=st.session_state["alert_webhook_url"]
        )
        st.session_state["reply_dispatch_webhook_url"] = st.text_input(
            "Chat Reply Make Webhook URL (optional)", value=st.session_state["reply_dispatch_webhook_url"]
        )
        st.session_state["tg_bot_token"] = st.text_input(
            "Telegram Bot Token", value=st.session_state["tg_bot_token"], type="password"
        )
        st.session_state["admin_notify_chat_id"] = st.text_input(
            "Your Telegram Chat ID (for 'Needs Feed' alerts)", value=st.session_state["admin_notify_chat_id"]
        )
        st.session_state["tg_chat_ids_raw"] = st.text_area(
            "Broadcast Telegram Chat IDs", value=st.session_state["tg_chat_ids_raw"], height=60
        )

        st.divider()
        st.markdown("**Email (SMTP) & TikTok**")
        st.session_state["smtp_host"] = st.text_input("SMTP Host", value=st.session_state["smtp_host"])
        st.session_state["smtp_port"] = st.number_input("SMTP Port", value=int(st.session_state["smtp_port"]), step=1)
        st.session_state["smtp_user"] = st.text_input("SMTP Username", value=st.session_state["smtp_user"])
        st.session_state["smtp_pass"] = st.text_input("SMTP Password", value=st.session_state["smtp_pass"], type="password")
        st.session_state["smtp_from"] = st.text_input("From Email", value=st.session_state["smtp_from"])
        st.session_state["smtp_use_tls"] = st.checkbox("Use STARTTLS", value=bool(st.session_state["smtp_use_tls"]))
        st.session_state["tiktok_endpoint_url"] = st.text_input("TikTok Endpoint URL", value=st.session_state["tiktok_endpoint_url"])
        st.session_state["tiktok_access_token"] = st.text_input("TikTok Token", value=st.session_state["tiktok_access_token"], type="password")

    if st.button("Sync Now", use_container_width=True):
        try:
            fetch_status(bridge_url, bridge_secret, st.session_state["cfg_symbols"], st.session_state["cfg_use_schedule"], req_timeout, force_hydrate=True)
            st.success("Synced")
        except Exception as exc:
            st.error(f"Sync failed: {exc}")


st.title("Malika Action Price Edge")

payload = st.session_state.get("last_payload") or {"status": "disconnected", "symbols_telemetry": {}}
telem_map = payload.get("symbols_telemetry") or {}

with st.expander("Signal Alert Dispatcher (WhatsApp · Ordinary SMS · All-in-One)", expanded=st.session_state["show_alert_section"]):
    st.markdown("**Quick Dispatch Mode Buttons:**")
    b1, b2, b3 = st.columns(3)
    with b1:
        if st.button("WhatsApp Only Mode", use_container_width=True):
            st.session_state["alert_channel_selected"] = "WHATSAPP_ONLY"
    with b2:
        if st.button("Ordinary SMS Only Mode", use_container_width=True):
            st.session_state["alert_channel_selected"] = "SMS_ONLY"
    with b3:
        if st.button("All-in-One Mode", use_container_width=True):
            st.session_state["alert_channel_selected"] = "ALL_IN_ONE"

    a_c1, a_c2, a_c3 = st.columns(3)
    with a_c1:
        alert_sym = st.selectbox("Alert Symbol", options=ALL_ALERT_SYMBOLS, index=0)
    with a_c2:
        ch_idx = ALERT_CHANNELS.index(st.session_state["alert_channel_selected"]) if st.session_state["alert_channel_selected"] in ALERT_CHANNELS else 0
        alert_ch = st.selectbox("Active Mode", options=ALERT_CHANNELS, index=ch_idx)
        st.session_state["alert_channel_selected"] = alert_ch
    with a_c3:
        st.session_state["include_welcome_cta"] = st.checkbox(
            "Add 'Welcome to Malika... Send back reply' note",
            value=bool(st.session_state["include_welcome_cta"]),
        )

    r_c1, r_c2, r_c3 = st.columns(3)
    with r_c1:
        st.session_state["alert_phones_raw"] = st.text_area(
            "Phone Numbers (WhatsApp & SMS)",
            value=st.session_state["alert_phones_raw"],
            placeholder="+255712345678, +255754000111",
            height=75,
        )
        uploaded_phones = st.file_uploader("Upload CSV/TXT Phones", type=["csv", "txt"], key="phones_upload")
    with r_c2:
        st.session_state["alert_emails_raw"] = st.text_area(
            "Emails (for All-in-One / Email)",
            value=st.session_state["alert_emails_raw"],
            placeholder="trader1@example.com",
            height=75,
        )
    with r_c3:
        st.session_state["alert_tiktok_targets_raw"] = st.text_area(
            "TikTok Tags (for All-in-One / TikTok)",
            value=st.session_state["alert_tiktok_targets_raw"],
            placeholder="@malika_edge_vip",
            height=75,
        )

    sym_info = telem_map.get(alert_sym) or {}
    default_msg = build_default_alert_message(alert_sym, sym_info, include_cta=st.session_state["include_welcome_cta"])
    st.session_state["alert_custom_msg"] = st.text_area(
        "Signal Message (leave blank for auto-formatted signal + welcome invite)",
        value=st.session_state["alert_custom_msg"],
        placeholder=default_msg,
        height=120,
    )

    if st.button("Dispatch Signal Now", type="primary", use_container_width=True):
        phones_list = parse_phone_numbers(st.session_state["alert_phones_raw"], uploaded_phones)
        emails_list = parse_emails(st.session_state["alert_emails_raw"])
        tiktok_list = parse_list_items(st.session_state["alert_tiktok_targets_raw"])

        dispatch_bulk_pips_alert(
            bridge_url=bridge_url,
            bridge_secret=bridge_secret,
            symbol=alert_sym,
            channel=alert_ch,
            phones=phones_list,
            custom_message=st.session_state["alert_custom_msg"],
            telem_info=sym_info,
            timeout=req_timeout,
            webhook_url=st.session_state["alert_webhook_url"],
            emails=emails_list,
            tiktok_targets=tiktok_list,
            include_cta=st.session_state["include_welcome_cta"],
        )

    render_alert_feedback(st.session_state.get("last_alert_response"))


with st.expander("Malika Chat Machine — Replies & 'Feed Me' Queue", expanded=True):
    needs_feed_count = sum(1 for t in st.session_state["chat_threads"] if t["status"] == "NEEDS_YOUR_FEED")
    auto_ans_count = sum(1 for t in st.session_state["chat_threads"] if t["status"] == "AUTO_ANSWERED")
    m1, m2 = st.columns(2)
    m1.metric("Needs Your Feed", needs_feed_count)
    m2.metric("Auto-Answered", auto_ans_count)

    st.markdown("**Simulate / Log Incoming Customer Reply**")
    ic1, ic2, ic3 = st.columns([2, 1.5, 3])
    with ic1:
        sim_cust = st.text_input("Customer Phone / ID", value="+255712345678", key="sim_cust_input")
    with ic2:
        sim_ch = st.selectbox("Reply Channel", ["WHATSAPP", "SMS"], key="sim_ch_input")
    with ic3:
        sim_txt = st.text_input("Customer Message", placeholder="e.g. Interested! When is the next Gold signal?", key="sim_txt_input")
    if st.button("Log Customer Reply & Run Malika Machine", use_container_width=True):
        if sim_txt.strip():
            process_incoming_customer_chat(sim_cust.strip(), sim_ch, sim_txt.strip(), req_timeout)
            st.rerun()

    st.divider()
    for idx, th in enumerate(st.session_state["chat_threads"]):
        badge = "NEEDS YOUR FEED" if th["status"] == "NEEDS_YOUR_FEED" else "AUTO-ANSWERED"
        st.markdown(f"**[{badge}]** `{th['customer']}` via **{th['channel']}** ({th['updated_at']})")
        st.write(f"Customer: *{th['customer_msg']}*")
        st.caption(f"Malika auto/hold message: {th['bot_reply']}")

        if th["status"] == "NEEDS_YOUR_FEED":
            feed_val = st.text_input(
                "Feed your reply to send to this customer:",
                value=th.get("your_feed", ""),
                key=f"feed_input_{th['id']}_{idx}",
            )
            if st.button("Send My Feed Reply", key=f"send_feed_{th['id']}_{idx}"):
                th["your_feed"] = feed_val.strip()
                th["status"] = "REPLIED_BY_YOU"
                th["updated_at"] = datetime.now().strftime("%H:%M:%S")
                reply_url = (st.session_state.get("reply_dispatch_webhook_url") or st.session_state.get("alert_webhook_url") or "").strip()
                if reply_url and th["your_feed"]:
                    send_make_webhook_alert(reply_url, f"{th['channel']}_HUMAN_FEED", th["customer"], "MALIKA_FEED", th["your_feed"], req_timeout)
                st.success(f"Sent your reply to {th['customer']}")
                st.rerun()
        elif th.get("your_feed"):
            st.success(f"Your reply sent: {th['your_feed']}")
