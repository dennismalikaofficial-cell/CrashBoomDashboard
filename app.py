from datetime import datetime
import time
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

FALLBACK_WEEKLY_SCHEDULE = {
    "Monday": ["Boom 1000 Index", "Crash 1000 Index"],
    "Tuesday": ["Boom 500 Index", "Crash 500 Index"],
    "Wednesday": ["Boom 1000 Index", "Crash 500 Index"],
    "Thursday": ["Boom 500 Index", "Crash 1000 Index"],
    "Friday": ["Boom 300 Index", "Crash 300 Index"],
    "Saturday": ["Boom 1000 Index", "Crash 1000 Index"],
    "Sunday": ["Boom 500 Index", "Crash 500 Index"],
}

st.set_page_config(page_title="Malika Boom & Crash Spike Edge", layout="wide")


def clean_bc_list(syms) -> list[str]:
    if not syms:
        return ["Boom 1000 Index", "Crash 1000 Index"]
    out = [s for s in syms if s in ALL_BOOM_CRASH]
    return out if out else ["Boom 1000 Index", "Crash 1000 Index"]


for k, v in {
    "bridge_schedule": None,
    "bridge_today_name": datetime.now().strftime("%A"),
    "last_payload": None,
    "cfg_hydrated": False,
    "cfg_auto_mode": False,
    "cfg_auto_pick": True,
    "cfg_pick_cadence": "HOURLY",
    "cfg_pick_count": 2,
    "cfg_use_schedule": False,
    "cfg_use_session": False,
    "cfg_sess_start": 16,
    "cfg_sess_end": 23,
    "cfg_use_rec_sl_tp": True,
    "cfg_use_rec_lot": False,
    "cfg_trail_sl_on": True,
    "cfg_trail_start_usd": 0.50,
    "cfg_trail_step_usd": 0.25,
    "cfg_max_syms": 2,
    "cfg_symbols": ["Boom 1000 Index", "Crash 1000 Index"],
    "cfg_timeframe": "M1",
    "cfg_lot": 0.20,
    "cfg_std_sl_on": False,
    "cfg_std_sl_pts": 500.0,
    "cfg_alt_sl_on": False,
    "cfg_alt_sl_pts": 800.0,
    "cfg_tp_on": False,
    "cfg_tp_pts": 300.0,
}.items():
    if k not in st.session_state:
        st.session_state[k] = v


def pill_html(label: str, is_on: bool, detail: str = "", accent: str = "emerald") -> str:
    state_txt = f"ON{f' ({detail})' if detail else ''}" if is_on else "OFF"
    cls = f"pill-on-{accent}" if is_on else "pill-off"
    icon = "⚡" if (is_on and accent == "amber") else ("🟢" if is_on else "⚪")
    return f'<span class="{cls}">{icon} {label}: {state_txt}</span>'


def hydrate_from_payload(payload: dict, force: bool = False):
    if not payload or payload.get("status") != "connected":
        return
    if st.session_state.get("cfg_hydrated") and not force:
        return

    if "auto_mode" in payload:
        st.session_state["cfg_auto_mode"] = bool(payload["auto_mode"])
    if "auto_pick_enabled" in payload:
        st.session_state["cfg_auto_pick"] = bool(payload["auto_pick_enabled"])
    if payload.get("auto_pick_cadence") in ("MINUTE", "HOURLY", "DAILY"):
        st.session_state["cfg_pick_cadence"] = payload["auto_pick_cadence"]
    if "auto_pick_count" in payload:
        st.session_state["cfg_pick_count"] = max(1, min(int(payload["auto_pick_count"]), 2))
    if "use_daily_schedule" in payload:
        st.session_state["cfg_use_schedule"] = bool(payload["use_daily_schedule"])
    if "use_session_window" in payload:
        st.session_state["cfg_use_session"] = bool(payload["use_session_window"])
    if "session_start_hour" in payload:
        st.session_state["cfg_sess_start"] = int(payload["session_start_hour"])
    if "session_end_hour" in payload:
        st.session_state["cfg_sess_end"] = int(payload["session_end_hour"])
    if "use_recommended_sl_tp" in payload:
        st.session_state["cfg_use_rec_sl_tp"] = bool(payload["use_recommended_sl_tp"])
    if "use_recommended_lot" in payload:
        st.session_state["cfg_use_rec_lot"] = bool(payload["use_recommended_lot"])
    if "trailing_sl_enabled" in payload:
        st.session_state["cfg_trail_sl_on"] = bool(payload["trailing_sl_enabled"])
    if "trail_start_dollars" in payload:
        st.session_state["cfg_trail_start_usd"] = float(payload["trail_start_dollars"])
    if "trail_step_dollars" in payload:
        st.session_state["cfg_trail_step_usd"] = float(payload["trail_step_dollars"])
    if "max_concurrent_symbols" in payload:
        st.session_state["cfg_max_syms"] = max(1, min(int(payload["max_concurrent_symbols"]), 4))
    if "std_sl_enabled" in payload:
        st.session_state["cfg_std_sl_on"] = bool(payload["std_sl_enabled"])
    if "std_sl_points" in payload:
        st.session_state["cfg_std_sl_pts"] = float(payload["std_sl_points"])
    if "alt_sl_enabled" in payload:
        st.session_state["cfg_alt_sl_on"] = bool(payload["alt_sl_enabled"])
    if "alt_sl_points" in payload:
        st.session_state["cfg_alt_sl_pts"] = float(payload["alt_sl_points"])
    if "manual_tp_enabled" in payload:
        st.session_state["cfg_tp_on"] = bool(payload["manual_tp_enabled"])
    if "tp_points" in payload:
        st.session_state["cfg_tp_pts"] = float(payload["tp_points"])
    if payload.get("timeframe"):
        st.session_state["cfg_timeframe"] = payload["timeframe"]
    if "lot" in payload:
        st.session_state["cfg_lot"] = float(payload["lot"])
    if payload.get("active_symbols") and not st.session_state.get("cfg_auto_pick") and not st.session_state.get("cfg_use_schedule"):
        st.session_state["cfg_symbols"] = clean_bc_list(payload["active_symbols"])

    st.session_state["cfg_hydrated"] = True


def fetch_status(
    bridge_url: str,
    bridge_secret: str,
    symbols: list[str],
    timeframe: str,
    use_sched: bool,
    timeout: int,
    force_hydrate: bool = False,
):
    r = requests.get(
        f"{bridge_url.rstrip('/')}/status",
        params={
            "secret": bridge_secret,
            "symbols": ",".join(clean_bc_list(symbols)),
            "timeframe": timeframe,
            "use_daily_schedule": use_sched,
        },
        timeout=timeout,
    )
    payload = r.json()
    if payload.get("scheduled_symbols"):
        st.session_state["bridge_schedule"] = clean_bc_list(payload["scheduled_symbols"])
    if payload.get("today_name"):
        st.session_state["bridge_today_name"] = payload["today_name"]
    st.session_state["last_payload"] = payload
    hydrate_from_payload(payload, force=force_hydrate)
    return payload


def push_mode_settings(bridge_url: str, bridge_secret: str, active_symbols: list[str], timeout: int):
    r = requests.post(
        f"{bridge_url.rstrip('/')}/set_mode",
        json={
            "secret": bridge_secret,
            "auto_mode": bool(st.session_state["cfg_auto_mode"]),
            "auto_pick_enabled": bool(st.session_state["cfg_auto_pick"]),
            "auto_pick_cadence": st.session_state["cfg_pick_cadence"],
            "auto_pick_count": int(st.session_state["cfg_pick_count"]),
            "use_daily_schedule": bool(st.session_state["cfg_use_schedule"]),
            "use_session_window": bool(st.session_state["cfg_use_session"]),
            "session_start_hour": int(st.session_state["cfg_sess_start"]),
            "session_end_hour": int(st.session_state["cfg_sess_end"]),
            "use_recommended_sl_tp": bool(st.session_state["cfg_use_rec_sl_tp"]),
            "use_recommended_lot": bool(st.session_state["cfg_use_rec_lot"]),
            "trailing_sl_enabled": bool(st.session_state["cfg_trail_sl_on"]),
            "trail_start_dollars": float(st.session_state["cfg_trail_start_usd"]),
            "trail_step_dollars": float(st.session_state["cfg_trail_step_usd"]),
            "max_concurrent_symbols": int(st.session_state["cfg_max_syms"]),
            "std_sl_enabled": bool(st.session_state["cfg_std_sl_on"]),
            "std_sl_points": float(st.session_state["cfg_std_sl_pts"]),
            "alt_sl_enabled": bool(st.session_state["cfg_alt_sl_on"]),
            "alt_sl_points": float(st.session_state["cfg_alt_sl_pts"]),
            "manual_tp_enabled": bool(st.session_state["cfg_tp_on"]),
            "tp_points": float(st.session_state["cfg_tp_pts"]),
            "symbols": clean_bc_list(active_symbols),
            "timeframe": st.session_state["cfg_timeframe"],
            "lot": float(st.session_state["cfg_lot"]),
        },
        timeout=timeout,
    )
    return r.json()


# ===================== SIDEBAR ACTION DRAWERS =====================
with st.sidebar:
    st.markdown("### 🎛️ Control Center")
    st.caption("Boom & Crash Spike Engine Only")

    with st.popover("🔐 MT5 Login & Bridge Connection", use_container_width=True):
        bridge_url = st.text_input("Bridge URL", value=BRIDGE_URL_DEFAULT)
        bridge_secret = st.text_input("Bridge Secret Key", value=BRIDGE_SECRET_DEFAULT, type="password")
        req_timeout = st.slider("Bridge Timeout (sec)", min_value=5, max_value=45, value=15)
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

    with st.popover("📅 Auto-Pair Finder & Symbols", use_container_width=True):
        st.session_state["cfg_auto_pick"] = st.toggle(
            "Auto-Search Best Pair(s)",
            value=st.session_state["cfg_auto_pick"],
            help="Scans all 6 Boom & Crash pairs and automatically picks the top 1 or 2 strongest trend/spike setups.",
        )
        cad_opts = ["MINUTE", "HOURLY", "DAILY"]
        st.session_state["cfg_pick_cadence"] = st.selectbox(
            "Search Cadence",
            options=cad_opts,
            index=cad_opts.index(st.session_state["cfg_pick_cadence"]),
        )
        st.session_state["cfg_pick_count"] = st.radio(
            "Best Pairs to Pick",
            options=[1, 2],
            index=1 if int(st.session_state["cfg_pick_count"]) == 2 else 0,
            horizontal=True,
        )

        st.divider()
        st.session_state["cfg_use_schedule"] = st.toggle(
            "Fallback Daily Rotation (When Auto-Pick OFF)",
            value=st.session_state["cfg_use_schedule"],
        )
        st.session_state["cfg_max_syms"] = st.slider(
            "Max Concurrent Spike Pairs",
            min_value=1,
            max_value=4,
            value=st.session_state["cfg_max_syms"],
        )
        today_name = st.session_state.get("bridge_today_name") or datetime.now().strftime("%A")
        todays_focus = clean_bc_list(
            st.session_state.get("bridge_schedule")
            or FALLBACK_WEEKLY_SCHEDULE.get(today_name, ALL_BOOM_CRASH[:2])
        )
        if st.session_state["cfg_auto_pick"]:
            st.info(f"Auto-Scanner picks **Top {st.session_state['cfg_pick_count']}** on **{st.session_state['cfg_pick_cadence']}** cadence.")
            resolved_syms = clean_bc_list(st.session_state["cfg_symbols"])[: int(st.session_state["cfg_pick_count"])]
        elif st.session_state["cfg_use_schedule"]:
            st.info(f"**{today_name}:** {', '.join(todays_focus)}")
            resolved_syms = todays_focus[: int(st.session_state["cfg_max_syms"])]
        else:
            picked = st.multiselect(
                "Manual Boom & Crash Pairs",
                options=ALL_BOOM_CRASH,
                default=clean_bc_list(st.session_state["cfg_symbols"]),
            )
            st.session_state["cfg_symbols"] = clean_bc_list(picked)
            resolved_syms = st.session_state["cfg_symbols"][: int(st.session_state["cfg_max_syms"])]

        st.divider()
        st.session_state["cfg_use_session"] = st.toggle(
            "Session Time Window (Local Hour)",
            value=st.session_state["cfg_use_session"],
            help="Optional: restricts new Auto Spike entries to your chosen local hours (e.g. 16:00-23:00 EAT).",
        )
        h1, h2 = st.columns(2)
        with h1:
            st.session_state["cfg_sess_start"] = st.number_input(
                "Start Hour (0-23)",
                min_value=0,
                max_value=23,
                value=int(st.session_state["cfg_sess_start"]),
                step=1,
            )
        with h2:
            st.session_state["cfg_sess_end"] = st.number_input(
                "End Hour (0-23)",
                min_value=0,
                max_value=23,
                value=int(st.session_state["cfg_sess_end"]),
                step=1,
            )

        if st.button("Apply Scanner & Symbol Settings", use_container_width=True):
            try:
                res = push_mode_settings(bridge_url, bridge_secret, resolved_syms, req_timeout)
                fetch_status(
                    bridge_url,
                    bridge_secret,
                    resolved_syms,
                    st.session_state["cfg_timeframe"],
                    st.session_state["cfg_use_schedule"],
                    req_timeout,
                    force_hydrate=True,
                )
                st.success(f"Applied ({res.get('status', 'ok')})")
            except Exception as exc:
                st.error(f"Failed: {exc}")

    with st.popover("🛡️ Auto Spike & Action-Price SL / TP", use_container_width=True):
        st.session_state["cfg_auto_mode"] = st.toggle(
            "Auto Spike Execution",
            value=st.session_state["cfg_auto_mode"],
        )
        c1, c2 = st.columns(2)
        with c1:
            tf_list = ["M1", "M5", "M15", "M30", "H1"]
            st.session_state["cfg_timeframe"] = st.selectbox(
                "Timeframe",
                tf_list,
                index=tf_list.index(st.session_state["cfg_timeframe"]),
            )
        with c2:
            st.session_state["cfg_lot"] = st.number_input(
                "Base Lot",
                min_value=0.01,
                max_value=10.0,
                value=float(st.session_state["cfg_lot"]),
                step=0.01,
            )

        st.session_state["cfg_use_rec_lot"] = st.toggle(
            "Allow Recommended Lot (Capital Tiers)",
            value=st.session_state["cfg_use_rec_lot"],
            help="ON: uses capital-tier recommended lot per Boom/Crash group. OFF: uses your manual Base Lot above.",
        )

        st.divider()
        st.session_state["cfg_use_rec_sl_tp"] = st.toggle(
            "Allow Recommended SL / TP (Action-Price ATR)",
            value=st.session_state["cfg_use_rec_sl_tp"],
            help="ON: anchors SL & TP directly to the entry action price using 1:2.2 ATR levels. OFF: uses your Action-Price Points below.",
        )

        st.session_state["cfg_trail_sl_on"] = st.toggle(
            "Moving / Trailing Profit-Lock SL",
            value=st.session_state["cfg_trail_sl_on"],
            help="Moves SL to Break-Even+ and ratchets profit floor up as spikes advance.",
        )
        t1, t2 = st.columns(2)
        with t1:
            st.session_state["cfg_trail_start_usd"] = st.number_input(
                "Lock Start ($)",
                min_value=0.10,
                max_value=200.0,
                value=float(st.session_state["cfg_trail_start_usd"]),
                step=0.10,
            )
        with t2:
            st.session_state["cfg_trail_step_usd"] = st.number_input(
                "Trail Step ($)",
                min_value=0.05,
                max_value=100.0,
                value=float(st.session_state["cfg_trail_step_usd"]),
                step=0.05,
            )

        st.divider()
        st.session_state["cfg_std_sl_on"] = st.toggle(
            "1000/500 Action-Price SL (Points)",
            value=st.session_state["cfg_std_sl_on"],
        )
        st.session_state["cfg_std_sl_pts"] = st.number_input(
            "1000/500 SL Distance (Points from Action Px)",
            min_value=20.0,
            max_value=50000.0,
            value=float(st.session_state["cfg_std_sl_pts"]),
            step=25.0,
        )

        st.session_state["cfg_alt_sl_on"] = st.toggle(
            "300 Series Action-Price SL (Points)",
            value=st.session_state["cfg_alt_sl_on"],
        )
        st.session_state["cfg_alt_sl_pts"] = st.number_input(
            "300 Series SL Distance (Points from Action Px)",
            min_value=20.0,
            max_value=50000.0,
            value=float(st.session_state["cfg_alt_sl_pts"]),
            step=25.0,
        )

        st.divider()
        st.session_state["cfg_tp_on"] = st.toggle(
            "Manual Action-Price TP (Points)",
            value=st.session_state["cfg_tp_on"],
        )
        st.session_state["cfg_tp_pts"] = st.number_input(
            "TP Distance (Points from Action Px)",
            min_value=20.0,
            max_value=50000.0,
            value=float(st.session_state["cfg_tp_pts"]),
            step=25.0,
        )

        if st.button("Apply Execution & SL/TP", use_container_width=True):
            try:
                res = push_mode_settings(bridge_url, bridge_secret, resolved_syms, req_timeout)
                fetch_status(
                    bridge_url,
                    bridge_secret,
                    resolved_syms,
                    st.session_state["cfg_timeframe"],
                    st.session_state["cfg_use_schedule"],
                    req_timeout,
                    force_hydrate=True,
                )
                st.success(f"Saved ({res.get('status', 'ok')})")
            except Exception as exc:
                st.error(f"Failed: {exc}")

    with st.popover("🎯 Quick Spike Order / Emergency Close", use_container_width=True):
        order_sym = st.selectbox("Boom / Crash Pair", options=ALL_BOOM_CRASH, index=0)
        default_side_idx = 0 if "BOOM" in order_sym.upper() else 1
        order_side = st.radio("Direction (BUY Boom / SELL Crash)", ["BUY", "SELL"], index=default_side_idx, horizontal=True)
        order_lot = st.number_input("Order Lot", min_value=0.01, max_value=10.0, value=float(st.session_state["cfg_lot"]), step=0.01)
        if st.button("🚀 Place Manual Spike Order", use_container_width=True):
            try:
                r = requests.post(
                    f"{bridge_url.rstrip('/')}/trade",
                    json={
                        "secret": bridge_secret,
                        "symbol": order_sym,
                        "action": order_side,
                        "lot": float(order_lot),
                        "use_recommended_sl_tp": bool(st.session_state["cfg_use_rec_sl_tp"]),
                        "use_recommended_lot": bool(st.session_state["cfg_use_rec_lot"]),
                        "std_sl_enabled": bool(st.session_state["cfg_std_sl_on"]),
                        "std_sl_points": float(st.session_state["cfg_std_sl_pts"]),
                        "alt_sl_enabled": bool(st.session_state["cfg_alt_sl_on"]),
                        "alt_sl_points": float(st.session_state["cfg_alt_sl_pts"]),
                        "apply_manual_tp": bool(st.session_state["cfg_tp_on"]),
                        "tp_points": float(st.session_state["cfg_tp_pts"]),
                    },
                    timeout=req_timeout,
                )
                res_j = r.json()
                st.info(res_j.get("message") or f"Filled @ {res_j.get('price')} | SL {res_j.get('sl')} | TP {res_j.get('tp')}")
                fetch_status(
                    bridge_url,
                    bridge_secret,
                    resolved_syms,
                    st.session_state["cfg_timeframe"],
                    st.session_state["cfg_use_schedule"],
                    req_timeout,
                )
            except Exception as exc:
                st.error(f"Order error: {exc}")

        st.divider()
        if st.button("🛑 Close All Bot Trades", use_container_width=True):
            try:
                r = requests.post(
                    f"{bridge_url.rstrip('/')}/close_all",
                    json={"secret": bridge_secret},
                    timeout=req_timeout,
                )
                st.warning(f"Closed {r.json().get('closed', 0)} trade(s)")
            except Exception as exc:
                st.error(f"Close all error: {exc}")

    st.divider()
    auto_refresh = st.toggle("🔄 Auto-Refresh (3s)", value=True)


# ===================== MAIN DYNAMIC DASHBOARD =====================
if st.session_state["last_payload"] is None:
    try:
        fetch_status(
            bridge_url,
            bridge_secret,
            resolved_syms,
            st.session_state["cfg_timeframe"],
            st.session_state["cfg_use_schedule"],
            req_timeout,
        )
    except Exception:
        pass

payload = st.session_state.get("last_payload")
live_auto = payload.get("auto_mode", st.session_state["cfg_auto_mode"]) if payload else st.session_state["cfg_auto_mode"]
live_pick_on = payload.get("auto_pick_enabled", st.session_state["cfg_auto_pick"]) if payload else st.session_state["cfg_auto_pick"]
live_pick_cad = payload.get("auto_pick_cadence", st.session_state["cfg_pick_cadence"]) if payload else st.session_state["cfg_pick_cadence"]
live_pick_cnt = payload.get("auto_pick_count", st.session_state["cfg_pick_count"]) if payload else st.session_state["cfg_pick_count"]
live_sched = payload.get("use_daily_schedule", st.session_state["cfg_use_schedule"]) if payload else st.session_state["cfg_use_schedule"]
live_sess = payload.get("use_session_window", st.session_state["cfg_use_session"]) if payload else st.session_state["cfg_use_session"]
live_sess_active = payload.get("session_active", True) if payload else True
live_sess_label = payload.get("session_label", f"{int(st.session_state['cfg_sess_start']):02d}:00-{int(st.session_state['cfg_sess_end']):02d}:00") if payload else f"{int(st.session_state['cfg_sess_start']):02d}:00-{int(st.session_state['cfg_sess_end']):02d}:00"
live_rec_lot = payload.get("use_recommended_lot", st.session_state["cfg_use_rec_lot"]) if payload else st.session_state["cfg_use_rec_lot"]
live_rec_sl_tp = payload.get("use_recommended_sl_tp", st.session_state["cfg_use_rec_sl_tp"]) if payload else st.session_state["cfg_use_rec_sl_tp"]
live_trail_sl = payload.get("trailing_sl_enabled", st.session_state["cfg_trail_sl_on"]) if payload else st.session_state["cfg_trail_sl_on"]
live_std_sl = payload.get("std_sl_enabled", st.session_state["cfg_std_sl_on"]) if payload else st.session_state["cfg_std_sl_on"]
live_alt_sl = payload.get("alt_sl_enabled", st.session_state["cfg_alt_sl_on"]) if payload else st.session_state["cfg_alt_sl_on"]
live_tp = payload.get("manual_tp_enabled", st.session_state["cfg_tp_on"]) if payload else st.session_state["cfg_tp_on"]
live_active_syms = payload.get("active_symbols") if (payload and payload.get("active_symbols")) else resolved_syms

hero_grad = (
    "linear-gradient(120deg, #064e3b 0%, #0f766e 52%, #b45309 100%)"
    if live_auto
    else "linear-gradient(120deg, #0f172a 0%, #1e3a8a 55%, #0e7490 100%)"
)
border_glow = "#3
