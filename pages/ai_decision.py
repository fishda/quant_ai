from __future__ import annotations

import pandas as pd
import streamlit as st

from services.ai_decision_service import get_ai_decision_snapshot
from ui.components import render_updated_at


def render_ai_decision_page() -> None:
    """AI decision center page."""
    st.header("🧠 AI 决策中心")
    render_updated_at()
    profile = st.session_state.get("refresh_profile", "中频")
    refresh_map = {"低频": 15, "中频": 8, "高频": 4}
    refresh_sec = st.slider(
        "实时刷新间隔(秒)",
        min_value=3,
        max_value=20,
        value=refresh_map.get(profile, 8),
        key="ai_refresh_sec",
        help=f"当前全局档位: {profile}",
    )
    if "ai_symbols" not in st.session_state:
        st.session_state["ai_symbols"] = ["510300.SS", "512690.SS"]

    def _on_symbols_change() -> None:
        # fragment 模式下，主动触发一次全页重跑，确保下方数据与选中标的同步
        st.rerun()

    st.multiselect(
        "信号标的",
        options=["512690.SS", "510300.SS", "515180.SS", "512480.SS"],
        key="ai_symbols",
        on_change=_on_symbols_change,
    )

    def _render_ai_snapshot() -> dict:
        symbols = list(st.session_state.get("ai_symbols", []))
        snap = get_ai_decision_snapshot(symbols)
        st.caption(
            f"模型版本: {snap['model_version']} | 数据源: {snap['source']} | 更新时间: {snap['updated_at']}"
        )
        health = snap["health"]
        cols = st.columns(4)
        cols[0].metric("7日命中率", f"{health['hit_rate_7d']:.2%}")
        cols[1].metric("30日命中率", f"{health['hit_rate_30d']:.2%}")
        cols[2].metric("漂移告警", "是" if health["drift_alert"] else "否")
        cols[3].metric("失效降级", "已降级" if health["degraded"] else "正常")
        if health["degraded"]:
            st.warning(health["degrade_reason"])
        st.markdown("---")
        st.subheader("📌 今日AI信号")
        signals_local = snap["signals"]
        if not signals_local:
            st.info("暂无可用信号，请调整标的或检查行情源。")
            return snap
        signal_df = pd.DataFrame(
            [
                {
                    "标的": s["symbol"],
                    "方向": s["direction"],
                    "置信度": f"{s['confidence']:.2%}",
                    "建议仓位": f"{s['position_suggestion']:.2%}",
                    "建议止损": f"{s['stop_loss']:.3f}",
                    "建议止盈": f"{s['take_profit']:.3f}",
                }
                for s in signals_local
            ]
        )
        st.dataframe(signal_df, use_container_width=True)
        st.subheader("🔎 可解释性（Top因子）")
        exp_rows = []
        for signal in signals_local:
            for factor in signal["explainability"]:
                exp_rows.append({"标的": signal["symbol"], "因子": factor["factor"], "贡献": factor["contribution"]})
        st.dataframe(pd.DataFrame(exp_rows), use_container_width=True, height=220)
        st.subheader("📉 最近特征变化")
        feat_rows = []
        for signal in signals_local:
            feat = signal["features"]
            feat_rows.append(
                {
                    "标的": signal["symbol"],
                    "现价": feat["price"],
                    "SMA10": feat["sma10"],
                    "SMA40": feat["sma40"],
                    "10日动量": feat["momentum_10d"],
                    "20日波动": feat["volatility_20d"],
                }
            )
        st.dataframe(pd.DataFrame(feat_rows), use_container_width=True)
        return snap

    if hasattr(st, "fragment"):
        @st.fragment(run_every=f"{refresh_sec}s")
        def _ai_fragment() -> None:
            snap_frag = _render_ai_snapshot()
            st.session_state["latest_ai_snapshot"] = snap_frag

        _ai_fragment()
    else:
        st.caption("当前版本不支持局部自动刷新，使用手动刷新。")
        if st.button("🔄 刷新AI信号", use_container_width=True):
            _render_ai_snapshot()
        else:
            _render_ai_snapshot()
