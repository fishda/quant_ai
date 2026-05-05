from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from services.backtest_job_service import (
    BacktestJobParams,
    get_backtest_job,
    list_backtest_job_history,
    submit_backtest_job,
)


def render_backtest_page() -> None:
    """策略回测页面"""
    st.header("🔍 策略回测实验室")
    st.caption(f"页面刷新时间: {datetime.now().strftime('%H:%M:%S')}")

    with st.expander("⚙️ 回测参数配置", expanded=True):
        col1, col2, col3 = st.columns(3)

        with col1:
            st.subheader("📌 基础参数")
            symbol = st.selectbox(
                "选择标的",
                ["512690.SS", "510300.SS", "515180.SS", "512480.SS"],
                index=0,
                key="backtest_symbol"
            )
            start_date = st.date_input("开始日期", value=datetime(2020, 1, 1), key="backtest_start_date")
            end_date = st.date_input("结束日期", value=datetime(2024, 12, 31), key="backtest_end_date")
            initial_cash = st.number_input("初始资金", value=100000, step=10000, key="backtest_initial_cash")

        with col2:
            st.subheader("📊 策略参数")
            st.selectbox(
                "策略类型",
                ["SMA双均线", "多因子", "反趋势", "情绪增强"],
                index=0,
                key="backtest_strategy_type"
            )
            short_window = st.slider("短期均线", 5, 30, 10, key="backtest_short_window")
            long_window = st.slider("长期均线", 30, 250, 40, key="backtest_long_window")
            st.checkbox("启用参数优化", value=False, key="backtest_opt_params")

        with col3:
            st.subheader("🎯 高级选项")
            fee_rate = st.number_input("手续费率", value=0.0005, format="%.4f", key="backtest_fee_rate")
            max_drawdown_stop = st.slider("最大回撤止损", 0.0, 0.5, 0.15, key="backtest_max_dd")
            price_source = st.selectbox("价格数据源", ["finshare"], index=0, key="backtest_price_source")
            disable_proxy = st.checkbox(
                "禁用系统代理（遇到 ProxyError 时开启）",
                value=False,
                help="如果你本机/环境变量配置了代理但代理不可用，在线数据源会报 ProxyError。勾选后会临时忽略 HTTP(S)_PROXY。",
                key="backtest_disable_proxy"
            )
            fetch_retries = st.number_input(
                "数据源重试次数",
                min_value=1,
                max_value=10,
                value=3,
                step=1,
                help="网络抖动/远端断开（RemoteDisconnected）时，提高重试次数可能恢复。",
                key="backtest_fetch_retries"
            )
            retry_sleep_sec = st.number_input(
                "重试间隔（秒）",
                min_value=0.0,
                max_value=10.0,
                value=1.5,
                step=0.5,
                key="backtest_retry_sleep"
            )
            uploaded_price_csv = st.file_uploader(
                "离线价格CSV（可选，优先于在线数据源）",
                type=["csv"],
                help="CSV需包含 date(或datetime/time) + Open/High/Low/Close/Volume 列（大小写不敏感）。",
                key="backtest_upload_csv"
            )
            use_sentiment = st.checkbox("使用情绪过滤", value=False, key="backtest_use_sentiment")
            st.slider("情绪阈值", -1.0, 1.0, 0.1, disabled=not use_sentiment, key="backtest_sentiment_threshold")

    if st.button("🚀 提交回测任务", type="primary", use_container_width=True):
        csv_path = None
        if uploaded_price_csv is not None:
            tmp_dir = Path("outputs")
            tmp_dir.mkdir(parents=True, exist_ok=True)
            tmp_path = tmp_dir / f"uploaded_price_{symbol}.csv"
            tmp_path.write_bytes(uploaded_price_csv.getvalue())
            csv_path = str(tmp_path)
        params = BacktestJobParams(
            symbol=symbol,
            start_date=start_date.strftime("%Y-%m-%d"),
            end_date=end_date.strftime("%Y-%m-%d"),
            initial_cash=float(initial_cash),
            short_window=int(short_window),
            long_window=int(long_window),
            fee_rate=float(fee_rate),
            max_drawdown_stop=float(max_drawdown_stop),
            price_source=price_source,
            disable_proxy=bool(disable_proxy),
            fetch_retries=int(fetch_retries),
            retry_sleep_sec=float(retry_sleep_sec),
            csv_path=csv_path,
        )
        job_id = submit_backtest_job(params, actor="web_user")
        st.session_state["active_backtest_job_id"] = job_id
        st.success(f"任务已提交: {job_id}")

    active_job_id = st.session_state.get("active_backtest_job_id", "")
    if active_job_id:
        st.markdown("---")
        st.subheader("🧵 当前任务进度")
        job = get_backtest_job(active_job_id)
        if job is None:
            st.warning("任务不存在或已清理。")
        else:
            st.caption(
                f"任务ID: {job['job_id']} | 状态: {job['status']} | "
                f"提交时间: {job.get('submitted_at', '--')} | 版本: {job.get('app_version', '--')}"
            )
            st.progress(int(job.get("progress", 0)))
            status = job.get("status")
            if status in {"queued", "running"}:
                st.info("任务执行中，页面将自动刷新。")
                time.sleep(2)
                st.rerun()
            elif status == "failed":
                st.error(f"回测失败: {job.get('error', '未知错误')}")
            elif status == "succeeded":
                metrics = job.get("metrics", {})
                cols = st.columns(4)
                cols[0].metric("总收益率", f"{float(metrics.get('total_return', 0.0)):.2%}")
                cols[1].metric("夏普比率", f"{float(metrics.get('sharpe', 0.0)):.2f}")
                cols[2].metric("最大回撤", f"{float(metrics.get('max_drawdown', 0.0)):.2%}")
                cols[3].metric("胜率", f"{float(metrics.get('win_rate', 0.0)):.2%}")
                result_path = job.get("result_path")
                if result_path and Path(result_path).exists():
                    bt_result = pd.read_csv(result_path, index_col=0)
                    st.caption(
                        f"完成时间: {job.get('finished_at', '--')} | 运行耗时: {job.get('elapsed_ms', 0)}ms | 结果文件: {result_path}"
                    )
                    fig = make_subplots(
                        rows=3,
                        cols=1,
                        shared_xaxes=True,
                        vertical_spacing=0.05,
                        subplot_titles=("权益曲线", "回撤", "持仓"),
                        row_heights=[0.5, 0.25, 0.25],
                    )
                    fig.add_trace(
                        go.Scatter(x=bt_result.index, y=bt_result["equity"], name="策略", line=dict(color="blue", width=2)),
                        row=1,
                        col=1,
                    )
                    if "benchmark_equity" in bt_result.columns:
                        fig.add_trace(
                            go.Scatter(
                                x=bt_result.index,
                                y=bt_result["benchmark_equity"],
                                name="基准",
                                line=dict(color="gray", width=1, dash="dash"),
                            ),
                            row=1,
                            col=1,
                        )
                    fig.add_trace(
                        go.Scatter(
                            x=bt_result.index,
                            y=bt_result["drawdown"] * 100,
                            name="回撤%",
                            fill="tozeroy",
                            line=dict(color="red"),
                        ),
                        row=2,
                        col=1,
                    )
                    fig.add_trace(
                        go.Scatter(x=bt_result.index, y=bt_result["position"], name="持仓", line=dict(color="green")),
                        row=3,
                        col=1,
                    )
                    fig.update_layout(height=800, showlegend=True, template="plotly_white")
                    st.plotly_chart(fig, use_container_width=True)
                    st.download_button(
                        label="📥 下载当前任务结果 (CSV)",
                        data=Path(result_path).read_text(encoding="utf-8"),
                        file_name=f"backtest_{active_job_id}.csv",
                        mime="text/csv",
                    )

    st.markdown("---")
    st.subheader("🗂️ 回测任务历史")
    history = list_backtest_job_history(limit=30)
    if not history:
        st.info("暂无回测任务历史。")
    else:
        history_df = pd.DataFrame(history)
        show_cols = [
            "job_id",
            "status",
            "submitted_at",
            "finished_at",
            "elapsed_ms",
            "app_version",
            "error",
        ]
        compact = history_df[[c for c in show_cols if c in history_df.columns]].copy()
        if "params" in history_df.columns:
            compact["symbol"] = history_df["params"].apply(lambda x: x.get("symbol", "") if isinstance(x, dict) else "")
            compact["date_range"] = history_df["params"].apply(
                lambda x: f"{x.get('start_date', '')}~{x.get('end_date', '')}" if isinstance(x, dict) else ""
            )
        st.dataframe(compact.tail(30), use_container_width=True)
