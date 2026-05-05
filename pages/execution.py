from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st
from services.execution_service import (
    get_engine_state,
    get_execution_runtime_meta,
    get_execution_status_cards,
    get_signal_diagnostic_rows,
    get_trade_log_rows,
    pause_engine,
    start_engine,
    stop_engine_and_flatten,
)
from ui.components import confirm_action, render_updated_at


def render_execution_page() -> None:
    """自动交易页面"""
    st.header("🤖 自动交易控制台")
    render_updated_at()
    meta = get_execution_runtime_meta()
    st.caption(
        f"数据源: {meta['source']} | 参考标的: {meta['ref_symbol']} | "
        f"更新时间: {meta['updated_at']} | 延迟: {meta['latency_ms']}ms"
    )
    mode = st.selectbox("交易模式", ["paper", "live"], index=0 if st.session_state.get("mode", "paper") == "paper" else 1, key="execution_mode")
    strategy_type = st.selectbox("运行策略", ["sma", "rsi", "multifactor"], index=0, key="execution_strategy_type")
    test_mode = st.checkbox("测试模式（最小交易单位=1）", value=bool(st.session_state.get("test_mode", False)), key="execution_test_mode")
    market_data_mode_ui = st.selectbox(
        "行情模式",
        ["真实实时", "历史模拟"],
        index=0 if st.session_state.get("market_data_mode", "realtime") == "realtime" else 1,
        key="execution_market_mode"
    )
    market_data_mode = "realtime" if market_data_mode_ui == "真实实时" else "historical_sim"
    sim_col1, sim_col2 = st.columns(2)
    with sim_col1:
        sim_start = st.date_input("模拟开始日期", value=st.session_state.get("sim_start_date", date(2024, 1, 1)), key="execution_sim_start")
    with sim_col2:
        sim_end = st.date_input("模拟结束日期", value=st.session_state.get("sim_end_date", date(2024, 12, 31)), key="execution_sim_end")
    st.session_state["mode"] = mode
    st.session_state["test_mode"] = test_mode
    st.session_state["market_data_mode"] = market_data_mode
    st.session_state["sim_start_date"] = sim_start
    st.session_state["sim_end_date"] = sim_end
    risk_reason = st.text_input("操作原因（审计必填）", value="", help="启动/暂停/平仓会写入审计日志。", key="execution_risk_reason")
    confirm_phrase = st.text_input("高危口令确认", value="", type="password", help="输入 CONFIRM 才能执行高危动作", key="execution_confirm_phrase")
    if mode == "live":
        st.error("🔴 当前为实盘模式（LIVE）- 所有委托将真实下单。")
    else:
        st.info("🟢 当前为模拟模式（PAPER）- 不会触发真实委托。")
    engine_state = get_engine_state()
    if engine_state.get("startup_pending", False):
        st.caption("引擎状态: 启动中 | 线程: 启动中")
    else:
        st.caption(f"引擎状态: {'运行中' if engine_state['running'] else '已停止'} | 线程: {'在线' if engine_state['thread_alive'] else '离线'}")

    status_col1, status_col2, status_col3 = st.columns(3)
    status_cards = get_execution_status_cards(trading_enabled=bool(st.session_state.get("trading", False)))
    with status_col1:
        st.metric(label=status_cards[0]["label"], value=status_cards[0]["value"], delta=status_cards[0]["delta"])
    with status_col2:
        st.metric(label=status_cards[1]["label"], value=status_cards[1]["value"], delta=status_cards[1]["delta"])
    with status_col3:
        st.metric(label=status_cards[2]["label"], value=status_cards[2]["value"], delta=status_cards[2]["delta"])

    st.markdown("---")
    st.subheader("🎮 交易控制")
    col1, col2, col3 = st.columns(3)
    with col1:
        allow_start = True
        if mode == "live":
            allow_start = confirm_action("start_live", "启动实盘自动交易", "实盘将触发真实委托，请确认风控参数。")
        allow_start = allow_start and confirm_phrase.strip().upper() == "CONFIRM" and bool(risk_reason.strip())
        if not allow_start:
            st.caption("启动条件：已确认高危操作 + 输入口令 CONFIRM + 填写操作原因")
        if st.button("▶️ 启动自动交易", type="primary", use_container_width=True, disabled=not allow_start):
            ok, msg = start_engine(
                mode=mode,
                short_window=int(st.session_state.get("sma_short", 10)),
                long_window=int(st.session_state.get("sma_long", 40)),
                check_interval=int(st.session_state.get("engine_interval", 60)),
                strategy_type=strategy_type,
                rsi_period=int(st.session_state.get("rsi_period", 14)),
                rsi_overbought=float(st.session_state.get("rsi_overbought", 70)),
                rsi_oversold=float(st.session_state.get("rsi_oversold", 30)),
                mf_vol_window=int(st.session_state.get("mf_vol_window", 20)),
                mf_vol_threshold_high=float(st.session_state.get("mf_vol_threshold_high", 0.40)),
                test_mode=bool(st.session_state.get("test_mode", False)),
                market_data_mode=str(st.session_state.get("market_data_mode", "realtime")),
                sim_start=st.session_state.get("sim_start_date", date(2024, 1, 1)).strftime("%Y-%m-%d"),
                sim_end=st.session_state.get("sim_end_date", date(2024, 12, 31)).strftime("%Y-%m-%d"),
                actor="web_user",
                reason=risk_reason.strip(),
            )
            st.session_state["trading"] = ok
            if ok:
                st.success(f"✅ {msg}")
                st.rerun()
            else:
                st.error(f"❌ {msg}")
    with col2:
        allow_pause = confirm_action("pause_trade", "暂停自动交易", "暂停后会停止策略调度，持仓不变。")
        allow_pause = allow_pause and confirm_phrase.strip().upper() == "CONFIRM" and bool(risk_reason.strip())
        if st.button("⏸️ 暂停交易", use_container_width=True, disabled=not allow_pause):
            ok, msg = pause_engine(actor="web_user", reason=risk_reason.strip())
            st.session_state["trading"] = False
            if ok:
                st.warning(f"⏸️ {msg}")
                st.rerun()
            else:
                st.error(f"❌ {msg}")
    with col3:
        allow_stop = confirm_action("stop_all", "停止并平仓", "该操作会清空当前策略持仓。")
        allow_stop = allow_stop and confirm_phrase.strip().upper() == "CONFIRM" and bool(risk_reason.strip())
        if st.button("⏹️ 停止并平仓", use_container_width=True, disabled=not allow_stop):
            ok, msg = stop_engine_and_flatten(actor="web_user", reason=risk_reason.strip())
            st.session_state["trading"] = False
            if ok:
                st.error(f"⏹️ {msg}")
                st.rerun()
            else:
                st.error(f"❌ {msg}")

    st.markdown("---")
    st.subheader("⚙️ 策略配置")
    strategy_tabs = st.tabs(["趋势策略", "反转策略", "多因子"])
    with strategy_tabs[0]:
        st.markdown("#### SMA趋势策略")
        cfg_col1, cfg_col2 = st.columns(2)
        with cfg_col1:
            st.number_input("短期均线", value=10, key="sma_short")
            st.number_input("长期均线", value=40, key="sma_long")
            st.number_input("检查间隔(秒)", min_value=10, max_value=600, value=60, key="engine_interval")
        with cfg_col2:
            st.checkbox("启用策略", value=True, key="enable_sma")
            st.selectbox("优先级", ["高", "中", "低"], index=1, key="priority_sma")
    with strategy_tabs[1]:
        st.markdown("#### RSI反转策略")
        st.number_input("RSI周期", value=14, key="rsi_period")
        st.number_input("超买阈值", value=70, key="rsi_overbought")
        st.number_input("超卖阈值", value=30, key="rsi_oversold")
    with strategy_tabs[2]:
        st.markdown("#### 多因子策略")
        st.multiselect(
            "选择因子",
            ["SMA趋势", "情绪分数", "波动率", "动量", "成交量"],
            default=["SMA趋势", "情绪分数"],
        )
        st.number_input("波动率窗口", min_value=10, max_value=120, value=20, key="mf_vol_window")
        st.number_input(
            "波动率上限(年化)",
            min_value=0.10,
            max_value=1.00,
            value=0.40,
            step=0.05,
            key="mf_vol_threshold_high",
        )
        st.success("多因子实时策略已启用（SMA趋势 + 波动率过滤）。")

    st.markdown("---")
    st.subheader("🧾 当前运行参数快照")
    config = engine_state.get("config", {})
    if config:
        st.json(config)
    else:
        preview_config = {
            "mode": mode,
            "strategy_type": strategy_type,
            "short_window": int(st.session_state.get("sma_short", 10)),
            "long_window": int(st.session_state.get("sma_long", 40)),
            "check_interval": int(st.session_state.get("engine_interval", 60)),
            "rsi_period": int(st.session_state.get("rsi_period", 14)),
            "rsi_overbought": float(st.session_state.get("rsi_overbought", 70)),
            "rsi_oversold": float(st.session_state.get("rsi_oversold", 30)),
            "mf_vol_window": int(st.session_state.get("mf_vol_window", 20)),
            "mf_vol_threshold_high": float(st.session_state.get("mf_vol_threshold_high", 0.40)),
            "test_mode": bool(st.session_state.get("test_mode", False)),
            "min_trade_lot": 1 if bool(st.session_state.get("test_mode", False)) else 100,
            "market_data_mode": str(st.session_state.get("market_data_mode", "realtime")),
            "sim_start": st.session_state.get("sim_start_date", date(2024, 1, 1)).strftime("%Y-%m-%d"),
            "sim_end": st.session_state.get("sim_end_date", date(2024, 12, 31)).strftime("%Y-%m-%d"),
        }
        st.info("引擎未启动，以下为待启动参数预览。")
        st.json(preview_config)
    st.markdown("---")
    if engine_state.get("last_error"):
        st.error(f"最近异常: {engine_state['last_error']}")
    else:
        st.info("最近异常: 无")
    st.markdown("---")
    st.subheader("🧪 信号诊断 / 📝 实时日志")

    def _render_live_tables() -> None:
        diagnostics_df = pd.DataFrame(get_signal_diagnostic_rows())
        if diagnostics_df.empty:
            st.caption("暂无诊断数据（启动后等待一次策略检查周期）。")
        else:
            st.dataframe(diagnostics_df, use_container_width=True)

        st.markdown("---")
        st.dataframe(pd.DataFrame(get_trade_log_rows()), use_container_width=True)

    if hasattr(st, "fragment"):
        refresh_sec = st.slider(
            "日志自动刷新间隔(秒)",
            min_value=1,
            max_value=10,
            value=int(st.session_state.get("execution_log_refresh_sec", 2)),
            key="execution_log_refresh_sec",
        )

        @st.fragment(run_every=f"{refresh_sec}s")
        def _live_log_fragment() -> None:
            _render_live_tables()

        _live_log_fragment()
    else:
        st.caption("当前版本不支持局部自动刷新。")
        if st.button("🔄 刷新日志与诊断", use_container_width=True):
            _render_live_tables()
        else:
            _render_live_tables()
