from __future__ import annotations

import pandas as pd
import streamlit as st
from services.portfolio_service import get_dashboard_snapshot
from ui.components import render_updated_at


def render_dashboard_page() -> None:
    """Render dashboard with current refresh timestamp."""
    st.header("🏠 系统概览")
    render_updated_at("数据更新时间")
    profile = st.session_state.get("refresh_profile", "中频")
    refresh_map = {"低频": 10, "中频": 5, "高频": 2}
    refresh_sec = refresh_map.get(profile, 5)

    def _render_dashboard_snapshot() -> None:
        snapshot = get_dashboard_snapshot()
        st.caption(
            f"数据源: {snapshot['source']} | 数据健康: {snapshot['source_health']} | "
            f"平均延迟: {snapshot['latency_ms']}ms | 更新时间: {snapshot['updated_at']}"
        )
        if snapshot.get("stale", False):
            st.warning("存在标的实时数据不可用，部分指标可能已降级。")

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
            st.info("暂无可用持仓数据。")
            return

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
