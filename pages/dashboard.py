from __future__ import annotations

import pandas as pd
import streamlit as st
from services.portfolio_service import get_dashboard_snapshot
from ui.components import render_updated_at
from ui.quick_actions import render_quick_actions, render_help_center


def render_dashboard_page() -> None:
    """重构后的仪表盘页面 - 更直观的信息展示"""
    st.header("🏠 Quant AI 系统概览")
    render_updated_at("数据更新时间")

    # 新手引导
    if "new_user_guided" not in st.session_state:
        st.session_state.new_user_guided = False

    if not st.session_state.new_user_guided:
        with st.expander("👋 欢迎使用 Quant AI！（点击关闭后不再显示）", expanded=True):
            st.markdown("""
            ### 🎉 首次使用指南

            欢迎来到 Quant AI 量化交易系统！以下是新手入门的快速路径：

            1️⃣ **🎯 智能选股** - 从热门ETF开始，筛选心仪标的
            2️⃣ **📚 战法超市** - 浏览策略库，查看策略说明
            3️⃣ **🧙 策略向导** - 按你的风格获得策略推荐
            4️⃣ **📊 组合优化** - 多策略组合，分散风险
            5️⃣ **📈 回测分析** - 验证策略效果，查看详细报告

            💡 提示：左侧可以配置刷新频率，右侧是各个功能页面。
            """)
            if st.button("我知道了！不再显示", key="dismiss_guide"):
                st.session_state.new_user_guided = True
                st.rerun()

    profile = st.session_state.get("refresh_profile", "中频")
    refresh_map = {"低频": 10, "中频": 5, "高频": 2}
    refresh_sec = refresh_map.get(profile, 5)

    # 快捷操作栏
    render_quick_actions()

    # 主要指标区域
    st.subheader("📊 核心指标")

    def _render_dashboard_snapshot() -> None:
        snapshot = get_dashboard_snapshot()

        st.caption(
            f"数据源: {snapshot['source']} | 数据健康: {snapshot['source_health']} | "
            f"平均延迟: {snapshot['latency_ms']}ms | 更新时间: {snapshot['updated_at']}"
        )
        if snapshot.get("stale", False):
            st.warning("⚠️ 存在标的实时数据不可用，部分指标可能已降级。")

        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric(
                label="💰 组合总值",
                value=f"¥{snapshot['total_value']:,.2f}",
                delta=f"数据源:{snapshot['source']}",
                delta_color="normal",
            )

        with col2:
            st.metric(
                label="📈 今日收益",
                value=f"¥{snapshot['day_pnl']:+,.2f}",
                delta=f"{(snapshot['day_pnl'] / max(snapshot['total_value'], 1.0)):+.2%}",
                delta_color="normal",
            )

        with col3:
            st.metric(
                label="⚠️ 当前回撤",
                value=f"-{snapshot['drawdown']:.2%}",
                delta="实时计算",
                delta_color="off",
            )

        with col4:
            st.metric(
                label="🎯 夏普比率",
                value=f"{snapshot['sharpe_proxy']:.2f}",
                delta="近似值",
                delta_color="normal",
            )

        st.markdown("---")
        st.subheader("📋 当前持仓")

        df_holdings = snapshot.get("holdings_df", pd.DataFrame())

        if df_holdings.empty:
            st.info("✅ 暂无可用持仓数据。")
            st.caption("💡 提示：访问【执行交易】页面可以添加模拟持仓")
        else:
            def _color_profit(value: str) -> str:
                if "+" in str(value):
                    return "color: green"
                if "-" in str(value):
                    return "color: red"
                return ""

            styled_df = df_holdings.style.applymap(_color_profit, subset=["盈亏"])
            st.dataframe(styled_df, use_container_width=True, height=200)

    if hasattr(st, "fragment"):
        @st.fragment(run_every=f"{refresh_sec}s")
        def _dashboard_fragment() -> None:
            _render_dashboard_snapshot()

        _dashboard_fragment()
    else:
        st.caption("当前版本不支持局部自动刷新，使用手动刷新。")
        if st.button("🔄 刷新总览", use_container_width=True):
            _render_dashboard_snapshot()
        else:
            _render_dashboard_snapshot()

    st.markdown("---")
    render_help_center()
