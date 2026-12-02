from datetime import datetime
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
    # HTF Trend -> M1 Entry -> H1 SL/TP defaults
    "cfg_htf_trend_on": True,
    "cfg_htf_primary": "H1",
    "cfg_htf_confirm_h4_d1": True,
    "cfg_m1_entry_tf": "M1",
    "cfg_m1_pullback_filter": True,
    "cfg_cooldown_bars": 5,
    "cfg_h1_sl_tp_on": True,
    "cfg_h1_sl_mult": 1.2,
    "cfg_h1_tp_rr": 2.0,
    # Existing SL/TP & execution defaults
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

    bool_map = {
        "auto_mode": "cfg_auto_mode",
        "auto_pick_enabled": "cfg_auto_pick",
        "use_daily_schedule": "cfg_use_schedule",
        "use_session_window": "cfg_use_session",
        "htf_trend_enabled": "cfg_htf_trend_on",
        "htf_confirm_h4_d1": "cfg_htf_confirm_h4_d1",
        "m1_pullback_filter": "cfg_m1_pullback_filter",
        "h1_sl_tp_enabled": "cfg_h1_sl_tp_on",
        "use_recommended_sl_tp": "cfg_use_rec_sl_tp",
        "use_recommended_lot": "cfg_use_rec_lot",
        "trailing_sl_enabled": "cfg_trail_sl_on",
        "std_sl_enabled": "cfg_std_sl_on",
        "alt_sl_enabled": "cfg_alt_sl_on",
        "manual_tp_enabled": "cfg_tp_on",
    }
    for p_key, s_key in bool_map.items():
        if p_key in payload:
            st.session_state[s_key] = bool(payload[p_key])

    if payload.get("auto_pick_cadence") in ("MINUTE", "HOURLY", "DAILY"):
        st.session_state["cfg_pick_cadence"] = payload["auto_pick_cadence"]
    if "auto_pick_count" in payload:
        st.session_state["cfg_pick_count"] = max(1, min(int(payload["auto_pick_count"]), 2))
    if "session_start_hour" in payload:
        st.session_state["cfg_sess_start"] = int(payload["session_start_hour"])
    if "session_end_hour" in payload:
        st.session_state["cfg_sess_end"] = int(payload["session_end_hour"])
    if payload.get("htf_primary") in ("H1", "H4", "D1"):
        st.session_state["cfg_htf_primary"] = payload["htf_primary"]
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
        st.session_state["cfg_max_syms"] = max(1, min(int(payload["max_concurrent_symbols"]), 4))
    if "std_sl_points" in payload:
        st.session_state["cfg_std_sl_pts"] = float(payload["std_sl_points"])
    if "alt_sl_points" in payload:
        st.session_state["cfg_alt_sl_pts"] = float(payload["alt_sl_points"])
    if "tp_points" in payload:
        st.session_state["cfg_tp_pts"] = float(payload["tp_points"])
    if payload.get("timeframe"):
        st.session_state["cfg_timeframe"] = payload["timeframe"]
    if "lot" in payload:
        st.session_state["cfg_lot"] = float(payload["lot"])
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
            "htf_trend_enabled": bool(st.session_state["cfg_htf_trend_on"]),
            "htf_primary": st.session_state["cfg_htf_primary"],
            "htf_confirm_h4_d1": bool(st.session_state["cfg_htf_confirm_h4_d1"]),
            "m1_entry_tf": st.session_state["cfg_m1_entry_tf"],
            "m1_pullback_filter": bool(st.session_state["cfg_m1_pullback_filter"]),
            "cooldown_bars": int(st.session_state["cfg_cooldown_bars"]),
            "h1_sl_tp_enabled": bool(st.session_state["cfg_h1_sl_tp_on"]),
            "h1_sl_atr_mult": float(st.session_state["cfg_h1_sl_mult"]),
            "h1_tp_rr": float(st.session_state["cfg_h1_tp_rr"]),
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
            st.info(
                f"Auto-Scanner picks **Top {st.session_state['cfg_pick_count']}** on **{st.session_state['cfg_pick_cadence']}** cadence."
            )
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

    with st.popover("🧭 HTF Trend (H1/H4/D1) → M1 Entry", use_container_width=True):
        st.session_state["cfg_htf_trend_on"] = st.toggle(
            "Require Higher-TF Trend Bias",
            value=st.session_state["cfg_htf_trend_on"],
            help="Checks higher-timeframe trend direction before allowing M1 spike/price-action entries.",
        )
        htf_opts = ["H1", "H4", "D1"]
        st.session_state["cfg_htf_primary"] = st.selectbox(
            "Primary Trend Timeframe",
            options=htf_opts,
            index=htf_opts.index(st.session_state["cfg_htf_primary"]),
        )
        st.session_state["cfg_htf_confirm_h4_d1"] = st.toggle(
            "Confirm With H4 / D1 Alignment",
            value=st.session_state["cfg_htf_confirm_h4_d1"],
            help="Avoids entering against major H4/D1 trend or key barriers.",
        )
        st.divider()
        st.session_state["cfg_m1_pullback_filter"] = st.toggle(
            "M1 Pullback / Rejection Entry Trigger",
            value=st.session_state["cfg_m1_pullback_filter"],
            help="Waits for a pullback/rejection on M1 aligned with HTF bias instead of chasing raw drift.",
        )
        st.session_state["cfg_cooldown_bars"] = st.slider(
            "Post-Signal / Post-SL Cooldown (M1 Bars)",
            min_value=0,
            max_value=30,
            value=int(st.session_state["cfg_cooldown_bars"]),
        )
        st.divider()
        st.session_state["cfg_h1_sl_tp_on"] = st.toggle(
            "Anchor SL & TP to H1 Structure",
            value=st.session_state["cfg_h1_sl_tp_on"],
            help="Uses H1 structure/ATR for stop-loss and target reward-to-risk once M1 entry triggers.",
        )
        s1, s2 = st.columns(2)
        with s1:
            st.session_state["cfg_h1_sl_mult"] = st.number_input(
                "H1 SL ATR Mult",
                min_value=0.3,
                max_value=5.0,
                value=float(st.session_state["cfg_h1_sl_mult"]),
                step=0.1,
            )
        with s2:
            st.session_state["cfg_h1_tp_rr"] = st.number_input(
                "H1 Target R:R",
                min_value=0.5,
                max_value=10.0,
                value=float(st.session_state["cfg_h1_tp_rr"]),
                step=0.25,
            )

        if st.button("Apply HTF / M1 / H1 Rules", use_container_width=True):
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
                "Entry Timeframe",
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
        order_lot = st.number_input(
            "Order Lot", min_value=0.01, max_value=10.0, value=float(st.session_state["cfg_lot"]), step=0.01
        )
        if st.button("🚀 Place Manual Spike Order", use_container_width=True):
            try:
                r = requests.post(
                    f"{bridge_url.rstrip('/')}/trade",
                    json={
                        "secret": bridge_secret,
                        "symbol": order_sym,
                        "action": order_side,
                        "lot": float(order_lot),
                        "htf_trend_enabled": bool(st.session_state["cfg_htf_trend_on"]),
                        "htf_primary": st.session_state["cfg_htf_primary"],
                        "htf_confirm_h4_d1": bool(st.session_state["cfg_htf_confirm_h4_d1"]),
                        "h1_sl_tp_enabled": bool(st.session_state["cfg_h1_sl_tp_on"]),
                        "h1_sl_atr_mult": float(st.session_state["cfg_h1_sl_mult"]),
                        "h1_tp_rr": float(st.session_state["cfg_h1_tp_rr"]),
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
                st.info(
                    res_j.get("message")
                    or f"Filled @ {res_j.get('price')} | SL {res_j.get('sl')} | TP {res_j.get('tp')}"
                )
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
@st.fragment(run_every=2 if auto_refresh else None)
def render_live_dashboard():
    try:
        fetch_status(
            bridge_url,
            bridge_secret,
            resolved_syms,
            st.session_state["cfg_timeframe"],
            st.session_state["cfg_use_schedule"],
            req_timeout,
        )
    except Exception as exc:
        if st.session_state.get("last_payload") is None:
            st.error(f"Bridge connection waiting: {exc}")

    payload = st.session_state.get("last_payload")
    live_auto = payload.get("auto_mode", st.session_state["cfg_auto_mode"]) if payload else st.session_state["cfg_auto_mode"]
    live_pick_on = (
        payload.get("auto_pick_enabled", st.session_state["cfg_auto_pick"]) if payload else st.session_state["cfg_auto_pick"]
    )
    live_pick_cad = (
        payload.get("auto_pick_cadence", st.session_state["cfg_pick_cadence"])
        if payload
        else st.session_state["cfg_pick_cadence"]
    )
    live_pick_cnt = (
        payload.get("auto_pick_count", st.session_state["cfg_pick_count"]) if payload else st.session_state["cfg_pick_count"]
    )
    live_sched = (
        payload.get("use_daily_schedule", st.session_state["cfg_use_schedule"])
        if payload
        else st.session_state["cfg_use_schedule"]
    )
    live_sess = (
        payload.get("use_session_window", st.session_state["cfg_use_session"])
        if payload
        else st.session_state["cfg_use_session"]
    )
    live_sess_active = payload.get("session_active", True) if payload else True
    live_sess_label = (
        payload.get(
            "session_label",
            f"{int(st.session_state['cfg_sess_start']):02d}:00-{int(st.session_state['cfg_sess_end']):02d}:00",
        )
        if payload
        else f"{int(st.session_state['cfg_sess_start']):02d}:00-{int(st.session_state['cfg_sess_end']):02d}:00"
    )
    live_htf_on = (
        payload.get("htf_trend_enabled", st.session_state["cfg_htf_trend_on"])
        if payload
        else st.session_state["cfg_htf_trend_on"]
    )
    live_htf_pri = (
        payload.get("htf_primary", st.session_state["cfg_htf_primary"])
        if payload
        else st.session_state["cfg_htf_primary"]
    )
    live_h1_sl_tp = (
        payload.get("h1_sl_tp_enabled", st.session_state["cfg_h1_sl_tp_on"])
        if payload
        else st.session_state["cfg_h1_sl_tp_on"]
    )
    live_rec_lot = (
        payload.get("use_recommended_lot", st.session_state["cfg_use_rec_lot"])
        if payload
        else st.session_state["cfg_use_rec_lot"]
    )
    live_rec_sl_tp = (
        payload.get("use_recommended_sl_tp", st.session_state["cfg_use_rec_sl_tp"])
        if payload
        else st.session_state["cfg_use_rec_sl_tp"]
    )
    live_trail_sl = (
        payload.get("trailing_sl_enabled", st.session_state["cfg_trail_sl_on"])
        if payload
        else st.session_state["cfg_trail_sl_on"]
    )
    live_std_sl = (
        payload.get("std_sl_enabled", st.session_state["cfg_std_sl_on"]) if payload else st.session_state["cfg_std_sl_on"]
    )
    live_alt_sl = (
        payload.get("alt_sl_enabled", st.session_state["cfg_alt_sl_on"]) if payload else st.session_state["cfg_alt_sl_on"]
    )
    live_tp = (
        payload.get("manual_tp_enabled", st.session_state["cfg_tp_on"]) if payload else st.session_state["cfg_tp_on"]
    )
    live_active_syms = payload.get("active_symbols") if (payload and payload.get("active_symbols")) else resolved_syms

    hero_grad = (
        "linear-gradient(120deg, #064e3b 0%, #0f766e 52%, #b45309 100%)"
        if live_auto
        else "linear-gradient(120deg, #0f172a 0%, #1e3a8a 55%, #0e7490 100%)"
    )
    border_glow = "#34d399" if live_auto else "#38bdf8"

    st.markdown(
        f"""
        <style>
        .hero-banner {{
            background: {hero_grad};
            border: 1px solid {border_glow};
            border-radius: 14px;
            padding: 16px 20px;
            color: #ffffff;
            margin-bottom: 12px;
            box-shadow: 0 8px 24px rgba(15, 23, 42, 0.16);
        }}
        .hero-title {{
            font-size: 1.65rem;
            font-weight: 800;
            margin: 0;
            letter-spacing: 0.2px;
        }}
        .hero-sub {{
            font-size: 0.88rem;
            opacity: 0.92;
            margin-top: 4px;
        }}
        .status-strip {{
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            margin-bottom: 14px;
        }}
        .pill-on-emerald {{
            background: linear-gradient(135deg, #dcfce7 0%, #bbf7d0 100%);
            color: #065f46;
            border: 1px solid #34d399;
            padding: 4px 12px;
            border-radius: 999px;
            font-size: 0.84rem;
            font-weight: 700;
        }}
        .pill-on-amber {{
            background: linear-gradient(135deg, #fef3c7 0%, #fde68a 100%);
            color: #92400e;
            border: 1px solid #f59e0b;
            padding: 4px 12px;
            border-radius: 999px;
            font-size: 0.84rem;
            font-weight: 700;
        }}
        .pill-off {{
            background: #f1f5f9;
            color: #475569;
            border: 1px solid #cbd5e1;
            padding: 4px 11px;
            border-radius: 999px;
            font-size: 0.84rem;
            font-weight: 600;
        }}
        </style>
        <div class="hero-banner">
            <div class="hero-title">⚡ Malika Boom & Crash Spike Edge</div>
            <div class="hero-sub">
                {"SPIKE ENGINE LIVE — HTF Trend (H1/H4/D1) + M1 Spike Entry + H1 SL/TP active" if live_auto else "SPIKE ENGINE STANDBY — Boom & Crash auto-scanner and telemetry ready"}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    sess_detail = f"{live_sess_label} {'ACTIVE' if live_sess_active else 'PAUSED'}"

    pills_markup = (
        '<div class="status-strip">'
        + pill_html("Auto Spike", bool(live_auto), st.session_state["cfg_timeframe"], accent="amber")
        + pill_html("HTF Trend", bool(live_htf_on), live_htf_pri, accent="emerald")
        + pill_html("H1 SL/TP", bool(live_h1_sl_tp), f"1:{st.session_state['cfg_h1_tp_rr']:.2f} R:R", accent="emerald")
        + pill_html("Auto-Pick", bool(live_pick_on), f"{live_pick_cad} Top {live_pick_cnt}", accent="amber")
        + pill_html("Rotation", bool(live_sched), st.session_state.get("bridge_today_name", ""), accent="emerald")
        + pill_html("Session", bool(live_sess), sess_detail, accent="emerald")
        + pill_html("Rec Lot", bool(live_rec_lot), "Capital Tier", accent="emerald")
        + pill_html("ActionPx SL/TP", bool(live_rec_sl_tp), "1:2.2 ATR", accent="emerald")
        + pill_html("Moving SL", bool(live_trail_sl), f"Start ${st.session_state['cfg_trail_start_usd']:.2f}", accent="amber")
        + pill_html("1000/500 SL", bool(live_std_sl), f"{int(st.session_state['cfg_std_sl_pts'])} pts", accent="emerald")
        + pill_html("300 Series SL", bool(live_alt_sl), f"{int(st.session_state['cfg_alt_sl_pts'])} pts", accent="emerald")
        + pill_html("Manual TP", bool(live_tp), f"{int(st.session_state['cfg_tp_pts'])} pts", accent="emerald")
        + f'<span class="pill-off">📌 Top Picked: {", ".join(live_active_syms)}</span>'
        + f'<span class="pill-off">🕒 Synced: {datetime.now().strftime("%H:%M:%S")}</span>'
        + "</div>"
    )
    st.markdown(pills_markup, unsafe_allow_html=True)

    b1, b2 = st.columns([3, 1])
    with b1:
        sync_clicked = st.button("📡 Sync Live Account & Spike Telemetry", use_container_width=True)
    with b2:
        refresh_clicked = st.button("🔄 Refresh Now", use_container_width=True)

    if sync_clicked or refresh_clicked:
        try:
            fetch_status(
                bridge_url,
                bridge_secret,
                resolved_syms,
                st.session_state["cfg_timeframe"],
                st.session_state["cfg_use_schedule"],
                req_timeout,
            )
            payload = st.session_state.get("last_payload")
        except Exception as exc:
            st.error(f"Sync timed out or failed: {exc}")

    if payload:
        if payload.get("status") != "connected":
            st.warning(payload.get("message", "Bridge not connected to MT5"))
        else:
            open_trades = payload.get("open_trades", [])
            m1, m2, m3 = st.columns(3)
            m1.metric("Balance ($)", f"{payload.get('balance', 0.0):.2f}")
            m2.metric("Equity ($)", f"{payload.get('equity', 0.0):.2f}")
            m3.metric("Open MT5 Trades", len(open_trades))

            if open_trades:
                active_pair_labels = [
                    f"{t['Symbol']} ({t['Type']} {t['Lot']} @ {t['Action Px']} | P/L: ${t['P/L ($)']})"
                    for t in open_trades
                ]
                st.success("🟢 **LIVE ON MT5:** " + "  •  ".join(active_pair_labels))
                st.dataframe(open_trades, use_container_width=True)

            if payload.get("exit_warnings"):
                for w in payload["exit_warnings"]:
                    st.warning(w.get("message"))

            tab_live, tab_trades, tab_ledger, tab_logs = st.tabs(
                ["📡 Spike Telemetry", "📈 Open Positions & Close", "📒 Trade Ledger", "🧾 Signal Log"]
            )

            with tab_live:
                telem = payload.get("symbol_telemetry", {})
                if telem:
                    rows = [
                        {
                            "Symbol": sym,
                            "Bias": info.get("side"),
                            "HTF Trend": info.get("htf_trend_bias", info.get("side")),
                            "H4/D1": info.get("htf_align_status", "—"),
                            "State / Signal": info.get("signal_action"),
                            "Confidence": info.get("confidence"),
                            "Rank Score": info.get("trend_rank_score", 0.0),
                            "Action Px": info.get("rec_entry"),
                            "Rec SL Px": f"{info.get('rec_sl_price')} ({info.get('rec_sl_points', 0)} pts)",
                            "Rec TP Px": f"{info.get('rec_tp_price')} ({info.get('rec_tp_points', 0)} pts)",
                            "RSI": info.get("rsi"),
                            "Environment": info.get("spike_environment"),
                            "Lot": info.get("effective_lot"),
                        }
                        for sym, info in telem.items()
                    ]
                    rows.sort(key=lambda r: r["Rank Score"], reverse=True)
                    st.dataframe(rows, use_container_width=True)
                else:
                    st.caption("Waiting for live Boom & Crash telemetry...")

            with tab_trades:
                if open_trades:
                    st.dataframe(open_trades, use_container_width=True)
                    tickets = [int(t["Ticket"]) for t in open_trades if "Ticket" in t]
                    q1, q2 = st.columns([2, 1])
                    with q1:
                        selected_ticket = st.selectbox("Ticket to Close", options=tickets)
                    with q2:
                        st.write("")
                        if st.button("❌ Quit Selected Trade", use_container_width=True):
                            r = requests.post(
                                f"{bridge_url.rstrip('/')}/close_ticket",
                                json={"secret": bridge_secret, "ticket": int(selected_ticket)},
                                timeout=req_timeout,
                            )
                            st.info(r.json().get("message", r.json().get("status")))
                            fetch_status(
                                bridge_url,
                                bridge_secret,
                                resolved_syms,
                                st.session_state["cfg_timeframe"],
                                st.session_state["cfg_use_schedule"],
                                req_timeout,
                            )
                else:
                    st.caption("No open trades right now.")

            with tab_ledger:
                ledger = payload.get("trade_ledger", [])
                if ledger:
                    st.dataframe(pd.DataFrame(ledger), use_container_width=True)
                else:
                    st.caption("No closed trade records yet.")

            with tab_logs:
                logs = payload.get("signal_logs", [])
                if logs:
                    st.dataframe(pd.DataFrame(logs), use_container_width=True)
                else:
                    st.caption("No signal logs yet.")


render_live_dashboard()
