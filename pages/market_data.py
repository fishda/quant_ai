from __future__ import annotations

import time
from datetime import datetime

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from services.market_service import get_realtime_quotes, get_source_status_rows
from src.data_fetch import get_price_data
from src.websocket_client import get_websocket_client


def render_market_data_page(websocket_available: bool) -> None:
    """Render realtime market page and data-source quality panel."""
    st.header("📈 实时行情监控")
    st.caption(f"页面刷新时间: {datetime.now().strftime('%H:%M:%S')}")

    col1, col2 = st.columns([1, 3])
    profile = st.session_state.get("refresh_profile", "中频")
    refresh_map = {"低频": 6, "中频": 3, "高频": 1}
    default_refresh = refresh_map.get(profile, 3)

    with col1:
        st.subheader("⚙️ 监控设置")
        symbols = st.multiselect(
            "选择监控标的",
            options=["512690.SS", "510300.SS", "515180.SS", "512480.SS", "512760.SS"],
            default=["512690.SS", "510300.SS"],
        )
        hist_price_source = st.selectbox("历史价格数据源", ["finshare"], index=0)
        use_websocket = st.checkbox("使用WebSocket实时推送", value=websocket_available)

        if st.button("🚀 启动实时监控", type="primary"):
            st.session_state["monitoring"] = True
            st.session_state["monitoring_symbols"] = symbols
            st.session_state["use_websocket"] = use_websocket
            if use_websocket and websocket_available:
                try:
                    if "ws_client" not in st.session_state:
                        st.session_state["ws_client"] = get_websocket_client()
                    client = st.session_state["ws_client"]
                    if client.connect():
                        for symbol in symbols:
                            client.subscribe(symbol)
                        st.success("✅ 实时行情监控已启动 (WebSocket)")
                    else:
                        st.warning("⚠️ WebSocket连接失败，已自动切换到轮询模式（请检查5000端口服务）")
                        st.session_state["use_websocket"] = False
                except Exception as exc:
                    st.warning(f"⚠️ WebSocket初始化失败: {exc}")
                    st.session_state["use_websocket"] = False
            else:
                st.success("✅ 实时行情监控已启动 (轮询模式)")

            # 给后台线程留少量启动时间，减少首次启动后立即获取为空的概率
            time.sleep(0.2)

        if st.button("🛑 停止监控"):
            st.session_state["monitoring"] = False
            if "ws_client" in st.session_state:
                try:
                    st.session_state["ws_client"].disconnect()
                except Exception:
                    pass
            st.info("监控已停止")

        st.markdown("---")
        st.subheader("🩺 数据源健康")
        status_rows = get_source_status_rows()
        st.dataframe(pd.DataFrame(status_rows), use_container_width=True, height=220)

    with col2:
        if not st.session_state.get("monitoring", False):
            st.warning("⚠️ 请点击左侧按钮启动实时监控")
        else:
            symbols = st.session_state.get("monitoring_symbols", symbols)
            st.info(f"🔄 正在监控 {len(symbols)} 个标的")

            def _render_quote_panel() -> None:
                quote_rows, error_symbols = get_realtime_quotes(symbols)
                if quote_rows:
                    st.dataframe(pd.DataFrame(quote_rows), use_container_width=True)
                if error_symbols:
                    st.warning(f"⚠️ 以下标的获取失败: {', '.join(error_symbols)}")

            # Streamlit >= 1.37: fragment supports partial timed rerun and avoids global page blocking.
            if hasattr(st, "fragment"):
                refresh_sec = st.slider(
                    "自动刷新间隔(秒)",
                    min_value=1,
                    max_value=10,
                    value=default_refresh,
                    key="market_refresh_sec",
                    help=f"当前全局档位: {profile}",
                )

                @st.fragment(run_every=f"{refresh_sec}s")
                def _live_quotes_fragment() -> None:
                    _render_quote_panel()

                _live_quotes_fragment()
            else:
                st.caption("当前版本不支持局部自动刷新，使用手动刷新模式。")
                if st.button("🔄 刷新行情", use_container_width=True):
                    _render_quote_panel()
                else:
                    _render_quote_panel()

    st.markdown("---")
    st.subheader("📊 价格走势")
    if symbols:
        fig = go.Figure()
        for symbol in symbols[:2]:
            try:
                history_df = get_price_data(
                    symbol,
                    "2024-01-01",
                    datetime.now().strftime("%Y-%m-%d"),
                    source=hist_price_source,
                )
                fig.add_trace(
                    go.Scatter(
                        x=history_df.index,
                        y=history_df["Close"],
                        mode="lines",
                        name=symbol,
                        line=dict(width=2),
                    )
                )
            except Exception:
                continue
        fig.update_layout(
            title="ETF价格走势",
            xaxis_title="日期",
            yaxis_title="价格",
            height=500,
            template="plotly_white",
        )
        st.plotly_chart(fig, use_container_width=True)
