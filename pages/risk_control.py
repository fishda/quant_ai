from __future__ import annotations

from datetime import datetime
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from src.data_fetch import get_price_data
from services.risk_control_service import (
    RiskControlEngine,
    calculate_atr,
    simulate_risk_control
)
from services.stock_picker_service import get_stock_name
from ui.components import render_updated_at


def render_risk_control_page() -> None:
    """智能风控引擎页面"""
    st.header("🛡️ 智能风控引擎")
    render_updated_at()

    tab1, tab2 = st.tabs(["📊 风控配置与回测", "⚙️ 风控参数设置"])

    with tab1:
        st.subheader("📊 风控回测")

        symbol_options = [
        ("512690.SS - 国泰中证证券公司ETF", "512690.SS"),
        ("510300.SS - 华泰柏瑞沪深300ETF", "510300.SS"),
        ("515180.SS - 易方达中证红利ETF", "515180.SS"),
        ("159915.SZ - 易方达创业板ETF", "159915.SZ"),
    ]
    symbol_display = [s[0] for s in symbol_options]
    symbol_map = {s[0]: s[1] for s in symbol_options}

    col1, col2, col3 = st.columns(3)

    with col1:
        selected_display = st.selectbox("交易标的", symbol_display, index=0, key="risk_control_symbol")
        symbol = symbol_map[selected_display]

        with col2:
            entry_date = st.date_input("入场日期", value=datetime(2023, 6, 1), key="risk_control_entry_date")

        with col3:
            entry_price = st.number_input("入场价格", value=1.0, min_value=0.01, step=0.01, key="risk_control_entry_price")

        st.markdown("#### 风控参数")

        col_r1, col_r2 = st.columns(2)

        with col_r1:
            use_stop_loss = st.checkbox("启用止损", value=True, key="risk_control_use_sl")
            stop_loss_pct = st.slider("止损比例 (%)", 1, 20, 5, key="risk_control_sl_pct") / 100.0 if use_stop_loss else 0

            use_take_profit = st.checkbox("启用止盈", value=True, key="risk_control_use_tp")
            take_profit_pct = st.slider("止盈比例 (%)", 5, 50, 15, key="risk_control_tp_pct") / 100.0 if use_take_profit else 0

            use_trailing = st.checkbox("启用追踪止损", value=True, key="risk_control_use_trailing")
            trailing_stop_pct = st.slider("追踪止损回调 (%)", 5, 30, 10, key="risk_control_trailing_pct") / 100.0 if use_trailing else 0
            trailing_activation_pct = st.slider("追踪止损激活 (%)", 1, 20, 5, key="risk_control_trailing_act") / 100.0 if use_trailing else 0

        with col_r2:
            use_time_stop = st.checkbox("启用时间止损", value=False, key="risk_control_use_time")
            max_hold_days = st.slider("最大持仓天数", 5, 60, 20, key="risk_control_max_days") if use_time_stop else 0

            use_volatility = st.checkbox("启用波动率止损", value=False, key="risk_control_use_vol")
            volatility_threshold = st.slider("波动率倍数", 1.0, 5.0, 3.0, key="risk_control_vol_threshold") if use_volatility else 0

        if st.button("🚀 开始风控回测", type="primary", use_container_width=True):
            with st.spinner("正在回测..."):
                try:
                    start_date = entry_date - datetime.timedelta(days=30)
                    end_date = datetime.now()

                    df = get_price_data(
                        symbol=symbol,
                        start=start_date.strftime("%Y-%m-%d"),
                        end=end_date.strftime("%Y-%m-%d"),
                        source="auto",
                        use_cache=True
                    )

                    if df.empty:
                        st.error("获取数据失败")
                        return

                    df["atr"] = calculate_atr(df)

                    entry_idx = len(df) - 60
                    if entry_idx < 0:
                        entry_idx = 0

                    result = simulate_risk_control(
                        df=df.iloc[entry_idx - 30:],
                        entry_date_idx=30,
                        entry_price=entry_price,
                        stop_loss_pct=stop_loss_pct,
                        take_profit_pct=take_profit_pct,
                        trailing_stop_pct=trailing_stop_pct,
                        trailing_activation_pct=trailing_activation_pct,
                        max_hold_days=max_hold_days if use_time_stop else 9999
                    )

                    st.markdown("---")
                    st.subheader("📋 回测结果")

                    col_m1, col_m2, col_m3, col_m4 = st.columns(4)

                    with col_m1:
                        st.metric("入场日期", result["entry_date"].strftime("%Y-%m-%d"))
                        st.metric("入场价格", f"¥{result['entry_price']:.3f}")

                    with col_m2:
                        st.metric("出场日期", result["exit_date"].strftime("%Y-%m-%d"))
                        st.metric("出场价格", f"¥{result['exit_price']:.3f}")

                    with col_m3:
                        st.metric("持仓天数", result["holding_days"])
                        st.metric("盈亏比例", f"{result['profit_pct']:+.2%}")

                    with col_m4:
                        exit_reason_map = {
                            "stop_loss": "止损",
                            "take_profit": "止盈",
                            "trailing_stop": "追踪止损",
                            "time_stop": "时间止损",
                            "volatility_stop": "波动率止损",
                            "max_hold_days": "超时出场"
                        }
                        st.metric("出场原因", exit_reason_map.get(result["exit_reason"], result["exit_reason"]))

                    if result["profit_pct"] > 0:
                        st.success(f"✅ 本次交易盈利 {result['profit_pct']:.2%}")
                    else:
                        st.warning(f"⚠️ 本次交易亏损 {abs(result['profit_pct']):.2%}")

                    st.markdown("---")
                    st.subheader("📈 交易图表")

                    plot_df = df.iloc[entry_idx - 30:entry_idx + result["holding_days"] + 5].copy()
                    plot_df["entry_price"] = result["entry_price"]
                    plot_df["stop_loss_line"] = result["entry_price"] * (1 - stop_loss_pct)
                    plot_df["take_profit_line"] = result["entry_price"] * (1 + take_profit_pct)
                    plot_df["highest_line"] = result["highest_price"]

                    fig = go.Figure()

                    fig.add_trace(go.Scatter(
                        x=plot_df.index,
                        y=plot_df["Close"],
                        name="价格",
                        line=dict(color="blue", width=2)
                    ))

                    fig.add_trace(go.Scatter(
                        x=plot_df.index,
                        y=plot_df["entry_price"],
                        name="入场价",
                        line=dict(color="green", width=1, dash="dash")
                    ))

                    if use_stop_loss:
                        fig.add_trace(go.Scatter(
                            x=plot_df.index,
                            y=plot_df["stop_loss_line"],
                            name="止损线",
                            line=dict(color="red", width=1, dash="dash")
                        ))

                    if use_take_profit:
                        fig.add_trace(go.Scatter(
                            x=plot_df.index,
                            y=plot_df["take_profit_line"],
                            name="止盈线",
                            line=dict(color="purple", width=1, dash="dash")
                        ))

                    fig.add_trace(go.Scatter(
                        x=plot_df.index,
                        y=plot_df["highest_line"],
                        name="最高价",
                        line=dict(color="orange", width=1, dash="dot")
                    ))

                    fig.add_vline(
                        x=result["exit_date"],
                        line_dash="dot",
                        line_color="gray",
                        annotation_text="出场"
                    )

                    fig.update_layout(
                        height=500,
                        showlegend=True,
                        template="plotly_white",
                        title="风控回测示意图"
                    )

                    st.plotly_chart(fig, use_container_width=True)

                    if result["alerts"]:
                        st.markdown("---")
                        st.subheader("⚠️ 触发规则记录")

                        for alert in result["alerts"]:
                            with st.container():
                                st.warning(alert.get("message", ""))

                except Exception as e:
                    st.error(f"回测失败: {str(e)}")
                    import traceback
                    st.code(traceback.format_exc())

    with tab2:
        st.subheader("⚙️ 风控参数详解")

        st.markdown("""
        ### 风控规则说明

        | 规则 | 说明 | 建议值 |
        |------|------|--------|
        | **止损** | 当亏损达到设定比例时自动平仓 | 5%-10% |
        | **止盈** | 当盈利达到设定比例时自动平仓 | 15%-30% |
        | **追踪止损** | 锁定部分盈利，当价格回落一定比例时平仓 | 回调10%-20% |
        | **时间止损** | 持仓超过设定天数后强制平仓 | 20-30天 |
        | **波动率止损** | 基于ATR计算，波动过大时止损 | 2-3倍ATR |
        """)

        st.markdown("---")

        col_t1, col_t2 = st.columns(2)

        with col_t1:
            st.markdown("### 保守型风控")
            st.markdown("""
            - 止损: 3%
            - 止盈: 10%
            - 追踪止损: 5%
            - 最大持仓: 10天
            """)

        with col_t2:
            st.markdown("### 激进型风控")
            st.markdown("""
            - 止损: 10%
            - 止盈: 30%
            - 追踪止损: 15%
            - 最大持仓: 60天
            """)

        st.markdown("---")
        st.caption("💡 提示: 合理的风控设置可以在市场不利时保护本金，在市场有利时锁定盈利")
