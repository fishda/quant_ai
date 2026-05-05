from __future__ import annotations

from datetime import datetime
import pandas as pd
import numpy as np
import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from src.strategy import get_all_strategies
from src.strategy.base import BaseStrategy
from src.data_fetch import get_price_data
from services.performance_analysis_service import (
    calculate_performance_metrics,
    analyze_drawdowns,
    generate_monthly_report,
    generate_summary_report
)
from services.stock_picker_service import get_stock_name
from ui.components import render_updated_at


def render_performance_analysis_page() -> None:
    """绩效分析页面"""
    st.header("📊 绩效分析深度报告")
    render_updated_at()

    strategies = get_all_strategies()
    strategy_names = [s.name for s in strategies]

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
        selected_strategy = st.selectbox("选择策略", strategy_names, index=0, key="performance_strategy")
    with col2:
        selected_display = st.selectbox("交易标的", symbol_display, index=0, key="performance_symbol")
        symbol = symbol_map[selected_display]
    with col3:
        start_date = st.date_input("开始日期", value=datetime(2023, 1, 1), key="performance_start_date")

    if st.button("🚀 生成分析报告", type="primary", use_container_width=True):
        with st.spinner("正在计算绩效指标..."):
            try:
                df = get_price_data(
                    symbol=symbol,
                    start=start_date.strftime("%Y-%m-%d"),
                    end=datetime.now().strftime("%Y-%m-%d"),
                    source="auto",
                    use_cache=True
                )

                if df.empty:
                    st.error("获取数据失败，请检查网络连接")
                    return

                strategy_map = {s.name: s for s in strategies}
                strategy = strategy_map[selected_strategy]
                params = strategy.get_default_params()
                result = strategy.generate_signals(df, params)

                df_with_signals = result.signals
                df_with_signals["return"] = df_with_signals["Close"].pct_change()
                df_with_signals["strategy_return"] = df_with_signals["position"].shift(1) * df_with_signals["return"]
                df_with_signals["strategy_equity"] = (1 + df_with_signals["strategy_return"]).cumprod()
                df_with_signals["benchmark_equity"] = (1 + df_with_signals["return"]).cumprod()

                metrics = calculate_performance_metrics(df_with_signals["strategy_equity"])
                drawdowns = analyze_drawdowns(df_with_signals["strategy_equity"])
                monthly_report = generate_monthly_report(df_with_signals["strategy_equity"])
                summary_report = generate_summary_report(df_with_signals["strategy_equity"], selected_strategy)

                col_m1, col_m2, col_m3, col_m4 = st.columns(4)
                with col_m1:
                    st.metric("总收益率", f"{metrics.total_return:.2%}")
                    st.metric("年化波动率", f"{metrics.annual_volatility:.2%}")
                with col_m2:
                    st.metric("年化收益率", f"{metrics.annual_return:.2%}")
                    st.metric("最大回撤", f"{metrics.max_drawdown:.2%}")
                with col_m3:
                    st.metric("夏普比率", f"{metrics.sharpe_ratio:.2f}")
                    st.metric("最长回撤期", f"{metrics.max_drawdown_duration}天")
                with col_m4:
                    st.metric("交易次数", metrics.total_trades)
                    st.metric("胜率", f"{metrics.win_rate:.2%}")

                st.markdown("---")
                st.subheader("📈 权益曲线与回撤")

                fig = make_subplots(
                    rows=2, cols=1,
                    shared_xaxes=True,
                    vertical_spacing=0.05,
                    subplot_titles=(
                        "权益曲线 (策略 vs 基准)",
                        "策略回撤"
                    ),
                    row_heights=[0.7, 0.3]
                )

                fig.add_trace(
                    go.Scatter(
                        x=df_with_signals.index,
                        y=df_with_signals["strategy_equity"],
                        name="策略",
                        line=dict(color="#1f77b4", width=2)
                    ),
                    row=1, col=1
                )

                fig.add_trace(
                    go.Scatter(
                        x=df_with_signals.index,
                        y=df_with_signals["benchmark_equity"],
                        name="基准",
                        line=dict(color="#7f7f7f", width=1, dash="dash")
                    ),
                    row=1, col=1
                )

                rolling_max = df_with_signals["strategy_equity"].cummax()
                drawdown = (rolling_max - df_with_signals["strategy_equity"]) / rolling_max

                fig.add_trace(
                    go.Scatter(
                        x=drawdown.index,
                        y=-drawdown * 100,
                        fill="tozeroy",
                        name="回撤",
                        line=dict(color="#d62728", width=1)
                    ),
                    row=2, col=1
                )

                fig.update_layout(
                    height=600,
                    showlegend=True,
                    template="plotly_white"
                )

                fig.update_yaxes(title_text="权益", row=1, col=1)
                fig.update_yaxes(title_text="回撤 (%)", row=2, col=1)

                st.plotly_chart(fig, use_container_width=True)

                st.markdown("---")
                st.subheader("📋 交易分析")

                if metrics.total_trades > 0:
                    col_t1, col_t2, col_t3 = st.columns(3)
                    with col_t1:
                        st.metric("总交易次数", metrics.total_trades)
                        st.metric("胜率", f"{metrics.win_rate:.2%}")
                        st.metric("平均盈利", f"{metrics.avg_profit_per_trade:.2%}")
                    with col_t2:
                        st.metric("盈利交易", metrics.winning_trades)
                        st.metric("最大盈利", f"{metrics.largest_win:.2%}")
                        st.metric("平均亏损", f"{metrics.avg_loss_per_trade:.2%}")
                    with col_t3:
                        st.metric("亏损交易", metrics.losing_trades)
                        st.metric("最大亏损", f"{metrics.largest_loss:.2%}")
                        st.metric("盈亏比", f"{metrics.profit_factor:.2f}")

                    st.markdown("---")
                    st.subheader("📊 连续盈亏分析")
                    col_c1, col_c2, col_c3 = st.columns(3)
                    with col_c1:
                        st.metric("连续最大盈利", metrics.consecutive_wins)
                    with col_c2:
                        st.metric("连续最大亏损", metrics.consecutive_losses)
                    with col_c3:
                        st.metric("平均持仓天数", f"{metrics.avg_hold_days:.1f}")

                st.markdown("---")
                st.subheader("📉 最大回撤分析 (Top 5)")
                if not drawdowns.empty:
                    display_drawdowns = drawdowns.copy()
                    display_drawdowns["max_drawdown_pct"] = display_drawdowns["max_drawdown_pct"] * 100
                    display_drawdowns = display_drawdowns.rename(
                        columns={"max_drawdown_pct": "最大回撤 (%)", "duration_days": "持续天数"}
                    )
                    st.dataframe(display_drawdowns, use_container_width=True)

                st.markdown("---")
                st.subheader("📆 月度回报")
                if not monthly_report.empty:
                    monthly_display = monthly_report.copy()
                    monthly_display["return"] = monthly_display["return"] * 100
                    monthly_display["cumulative_return"] = monthly_display["cumulative_return"] * 100

                    monthly_display.columns = ["月回报 (%)", "累计回报 (%)"]

                    col_bar1, col_bar2 = st.columns([2, 1])

                    with col_bar1:
                        fig_monthly = go.Figure()
                        fig_monthly.add_trace(
                            go.Bar(
                                x=monthly_display.index,
                                y=monthly_display["月回报 (%)"],
                                name="月回报",
                                marker=dict(color="#1f77b4")
                            )
                        )
                        fig_monthly.update_layout(
                            height=400,
                            title="月度回报 (%)",
                            template="plotly_white"
                        )
                        st.plotly_chart(fig_monthly, use_container_width=True)

                    with col_bar2:
                        st.dataframe(monthly_display, use_container_width=True)

                st.markdown("---")
                st.subheader("📄 文本报告")

                with st.expander("查看完整报告", expanded=False):
                    st.markdown(summary_report)

                col_exp1, col_exp2 = st.columns(2)
                with col_exp1:
                    st.download_button(
                        "📥 下载报告 (Markdown)",
                        data=summary_report,
                        file_name=f"{selected_strategy.replace(' ', '_')}_report.md",
                        mime="text/markdown"
                    )
                with col_exp2:
                    csv_data = monthly_report.to_csv(index=True, encoding="utf-8-sig")
                    st.download_button(
                        "📥 下载月度回报 (CSV)",
                        data=csv_data,
                        file_name=f"{selected_strategy.replace(' ', '_')}_monthly_returns.csv",
                        mime="text/csv"
                    )

            except Exception as e:
                st.error(f"分析失败: {str(e)}")
                import traceback
                with st.expander("查看错误详情"):
                    st.code(traceback.format_exc())
