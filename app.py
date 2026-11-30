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
            {"SPIKE ENGINE LIVE — Auto-searching top Boom/Crash setups & hunting spikes with profit locks" if live_auto else "SPIKE ENGINE STANDBY — Boom & Crash auto-scanner and telemetry ready"}
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

sess_detail = f"{live_sess_label} {'ACTIVE' if live_sess_active else 'PAUSED'}"

pills_markup = (
    '<div class="status-strip">'
    + pill_html("Auto Spike", bool(live_auto), st.session_state["cfg_timeframe"], accent="amber")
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
                st.caption("Click Sync Live Account & Spike Telemetry to load Boom & Crash intelligence.")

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
                        st.rerun()
            else:
                st.caption("No open trades right now.")

        with tab_ledger:
            journal_rows = payload.get("journal", [])
            if journal_rows:
                df_j = pd.DataFrame(journal_rows)
                drop_cols = [c for c in df_j.columns if c is None or str(c).strip() in ("", "null", "None")]
                if drop_cols:
                    df_j = df_j.drop(columns=drop_cols)
                df_j["Profit_Num"] = pd.to_numeric(df_j.get("Profit_USD", 0.0), errors="coerce").fillna(0.0)
                df_j = df_j.sort_values(by="Time", ascending=False).reset_index(drop=True)
                today_prefix = datetime.now().strftime("%Y-%m-%d")
                todays_pl = df_j.loc[df_j["Time"].astype(str).str.startswith(today_prefix), "Profit_Num"].sum()
                clean_export_df = df_j.drop(columns=["Profit_Num"])

                l1, l2 = st.columns([3, 1])
                with l1:
                    st.caption(
                        f"Logged Deals: {len(df_j)} | Today's P/L ({today_prefix}): ${todays_pl:+.2f} | All-Time Journal P/L: ${df_j['Profit_Num'].sum():+.2f}"
                    )
                with l2:
                    st.download_button(
                        label="⬇️ Download Ledger CSV",
                        data=clean_export_df.to_csv(index=False).encode("utf-8"),
                        file_name=f"malika_boom_crash_ledger_{today_prefix}.csv",
                        mime="text/csv",
                        use_container_width=True,
                    )

                st.dataframe(clean_export_df, use_container_width=True)
            else:
                st.caption("No closed deals recorded in `trade_journal.csv` yet.")

        with tab_logs:
            if payload.get("signal_history"):
                for line in payload["signal_history"][:20]:
                    st.text(line)
            else:
                st.caption("No recent signals or guard events yet.")

if auto_refresh:
    time.sleep(3)
    st.rerun()
