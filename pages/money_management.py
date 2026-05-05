from __future__ import annotations

import streamlit as st
from services.money_management_service import (
    calculate_kelly_fraction,
    calculate_fixed_ratio_position,
    calculate_volatility_adjusted_position,
    calculate_position_with_risk_management,
    split_position_among_signals,
    calculate_position_size_from_stop_loss
)
from ui.components import render_updated_at


def render_money_management_page() -> None:
    """资金管理页面"""
    st.header("💰 资金管理")
    render_updated_at()

    tab1, tab2, tab3 = st.tabs(["📊 仓位计算器", "📋 多信号分仓", "📐 止损仓位"])

    with tab1:
        st.subheader("📊 仓位计算器")

        col1, col2 = st.columns(2)

        with col1:
            total_capital = st.number_input("总资金", value=100000.0, min_value=0.0, step=1000.0)
            entry_price = st.number_input("入场价格", value=100.0, min_value=0.01, step=0.1)
            stop_loss_pct = st.slider("止损比例 (%)", 1, 20, 5) / 100.0

        with col2:
            method = st.selectbox(
                "计算方法",
                ["kelly", "fixed", "volatility"],
                format_func=lambda x: {
                    "kelly": "凯利公式",
                    "fixed": "固定比例",
                    "volatility": "波动率调整"
                }[x]
            )
            win_rate = st.slider("预计胜率 (%)", 20, 80, 50) / 100.0
            avg_win_pct = st.slider("预计盈利比例 (%)", 1, 30, 5) / 100.0
            avg_loss_pct = st.slider("预计亏损比例 (%)", 1, 20, 3) / 100.0

        current_volatility = st.slider("当前波动率 (%)", 1, 50, 20) / 100.0
        current_drawdown = st.slider("当前回撤 (%)", 0, 50, 0) / 100.0
        max_drawdown_limit = st.slider("最大回撤限制 (%)", 5, 50, 20) / 100.0

        if st.button("🧮 计算仓位", type="primary"):
            result = calculate_position_with_risk_management(
                total_capital=total_capital,
                entry_price=entry_price,
                stop_loss_pct=stop_loss_pct,
                win_rate=win_rate,
                avg_win_pct=avg_win_pct,
                avg_loss_pct=avg_loss_pct,
                current_volatility=current_volatility,
                current_drawdown=current_drawdown,
                max_drawdown_limit=max_drawdown_limit,
                method=method
            )

            st.markdown("---")
            st.subheader("📋 仓位建议")

            col_r1, col_r2, col_r3 = st.columns(3)

            with col_r1:
                st.metric("建议股数", f"{result['position_shares']:,}")
                st.metric("仓位市值", f"¥{result['position_value']:,.2f}")

            with col_r2:
                st.metric("仓位比例", f"{result['position_pct']:.2%}")
                st.metric("风险金额", f"¥{result['risk_amount']:,.2f}")

            with col_r3:
                st.metric("风险比例", f"{result['risk_pct']:.2%}")
                st.metric("回撤保护", f"{result['drawdown_protection']:.2%}")

            if result.get("kelly_pct", 0) > 0:
                st.info(f"💡 凯利公式建议仓位比例: {result['kelly_pct']:.2%}")

            if current_drawdown > 0:
                st.warning(f"⚠️ 当前回撤 {current_drawdown:.2%}，已启用仓位保护")

    with tab2:
        st.subheader("📋 多信号分仓")

        st.markdown("### 信号配置")

        signal_count = st.selectbox("信号数量", [1, 2, 3, 4, 5], index=1)

        signals = []
        for i in range(signal_count):
            with st.expander(f"信号 {i+1}", expanded=True):
                col_s1, col_s2, col_s3 = st.columns(3)
                with col_s1:
                    symbol = st.text_input(f"标的代码", value=f"股票{i+1}", key=f"symbol_{i}")
                with col_s2:
                    confidence = st.slider(f"信号置信度", 0.0, 1.0, 0.8, key=f"conf_{i}")
                with col_s3:
                    entry_price = st.number_input(f"入场价格", value=100.0, key=f"price_{i}")

                signals.append({
                    "symbol": symbol,
                    "confidence": confidence,
                    "entry_price": entry_price
                })

        split_method = st.selectbox(
            "分仓方法",
            ["equal", "confidence"],
            format_func=lambda x: {"equal": "等权分仓", "confidence": "按置信度分仓"}[x]
        )

        total_capital_split = st.number_input("总资金", value=100000.0, min_value=0.0, step=1000.0, key="split_capital")

        if st.button("📊 计算分仓", type="primary"):
            results = split_position_among_signals(
                total_capital=total_capital_split,
                signals=signals,
                method=split_method
            )

            st.markdown("---")
            st.subheader("📋 分仓结果")

            import pandas as pd
            df_results = pd.DataFrame(results)
            df_results["allocated_capital"] = df_results["allocated_capital"].apply(lambda x: f"¥{x:,.2f}")
            df_results["position_value"] = df_results["position_value"].apply(lambda x: f"¥{x:,.2f}")

            st.dataframe(
                df_results[["symbol", "confidence", "allocated_capital", "shares", "position_value"]],
                use_container_width=True
            )

            total_allocated = sum(r["allocated_capital"] for r in results)
            total_position = sum(r["position_value"] for r in results)

            col_t1, col_t2 = st.columns(2)
            with col_t1:
                st.metric("已分配资金", f"¥{total_allocated:,.2f}")
            with col_t2:
                st.metric("实际仓位市值", f"¥{total_position:,.2f}")

    with tab3:
        st.subheader("📐 止损仓位计算")

        col_d1, col_d2 = st.columns(2)

        with col_d1:
            total_capital_stop = st.number_input("总资金", value=100000.0, min_value=0.0, step=1000.0, key="stop_capital")
            entry_price_stop = st.number_input("入场价格", value=100.0, min_value=0.01, step=0.1, key="stop_entry")
            stop_loss_price = st.number_input("止损价格", value=95.0, min_value=0.01, step=0.1, key="stop_loss")

        with col_d2:
            risk_pct_stop = st.slider("风险比例 (%)", 1, 10, 2) / 100.0

        if st.button("🧮 计算止损仓位", type="primary"):
            result = calculate_position_size_from_stop_loss(
                total_capital=total_capital_stop,
                entry_price=entry_price_stop,
                stop_loss_price=stop_loss_price,
                risk_pct=risk_pct_stop
            )

            st.markdown("---")
            st.subheader("📋 止损仓位建议")

            col_s1, col_s2, col_s3 = st.columns(3)

            with col_s1:
                st.metric("建议股数", f"{result['position_shares']:,}")
                st.metric("每份风险", f"¥{result['risk_per_share']:.2f}")

            with col_s2:
                st.metric("仓位市值", f"¥{result['position_value']:,.2f}")
                st.metric("实际风险", f"{result['actual_risk_pct']:.2%}")

            with col_s3:
                st.metric("仓位比例", f"{result['position_pct']:.2%}")
                st.metric("盈亏平衡需涨", f"{(1-result['position_pct'])*100:.1f}%")

            if result["position_shares"] == 0:
                st.error("❌ 风险比例过高，建议降低风险或增加资金")

    st.markdown("---")
    st.caption("💡 提示: 凯利公式提供理论最优仓位，但实际建议使用一半凯利以降低波动性")
