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
from services.portfolio_service import (
    calculate_correlation_matrix,
    equal_weight_allocation,
    risk_parity_allocation,
    optimize_weights_for_sharpe,
    calculate_portfolio_metrics,
    compare_strategies
)
from services.stock_picker_service import get_stock_name
from ui.components import render_updated_at


def render_portfolio_page() -> None:
    """策略组合优化页面"""
    st.header("📊 策略组合优化")
    render_updated_at()

    strategies = get_all_strategies()
    strategy_names = [s.name for s in strategies]
    strategy_map = {s.name: s for s in strategies}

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
        selected_display = st.selectbox("交易标的", symbol_display, index=0, key="portfolio_symbol")
        symbol = symbol_map[selected_display]
    with col2:
        start_date = st.date_input("开始日期", value=datetime(2023, 1, 1), key="portfolio_start_date")
    with col3:
        end_date = st.date_input("结束日期", value=datetime.now(), key="portfolio_end_date")

    st.markdown("---")
    st.subheader("📋 选择组合策略（至少选择2个）")

    selected_strategies = st.multiselect(
        "策略列表",
        strategy_names,
        default=strategy_names[:2] if len(strategy_names) >= 2 else [],
        key="portfolio_selected_strategies"
    )

    if len(selected_strategies) < 2:
        st.warning("请至少选择2个策略进行组合")
        return

    st.markdown("---")
    st.subheader("⚙️ 组合配置")

    col_w1, col_w2 = st.columns(2)
    with col_w1:
        allocation_method = st.selectbox(
            "配置方法",
            ["等权重", "风险平价", "夏普加权", "优化权重"],
            key="portfolio_allocation_method"
        )

    if st.button("🚀 开始组合回测", type="primary", use_container_width=True):
        with st.spinner("正在回测组合策略..."):
            try:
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

                returns_dict = {}
                result_list = []

                for strat_name in selected_strategies:
                    strat = strategy_map[strat_name]
                    params = strat.get_default_params()

                    result = strat.generate_signals(df, params)
                    result_list.append({
                        "name": strat_name,
                        "metrics": result.metrics
                    })

                    df_temp = result.signals.copy()
                    df_temp["return"] = df_temp["Close"].pct_change()
                    df_temp["strategy_return"] = df_temp["position"].shift(1) * df_temp["return"]
                    returns_dict[strat_name] = df_temp["strategy_return"].fillna(0)

                returns_df = pd.DataFrame(returns_dict)

                st.markdown("---")
                st.subheader("📊 单策略回测对比")

                comparison_df = compare_strategies(result_list)
                st.dataframe(
                    comparison_df.style.format({
                        "总收益率": "{:.2%}",
                        "夏普比率": "{:.2f}",
                        "最大回撤": "{:.2%}",
                        "胜率": "{:.2%}"
                    }),
                    use_container_width=True
                )

                st.markdown("---")
                st.subheader("🔗 相关性分析")

                if len(selected_strategies) >= 2:
                    corr_matrix = calculate_correlation_matrix(returns_df)
                    if not corr_matrix.empty:
                        fig_corr = go.Figure(data=go.Heatmap(
                            z=corr_matrix.values,
                            x=corr_matrix.columns,
                            y=corr_matrix.columns,
                            colorscale="RdBu",
                            zmid=0,
                            text=np.round(corr_matrix.values, 2),
                            texttemplate="%{text}",
                            textfont={"size": 10},
                            colorbar_title="相关性"
                        ))
                        fig_corr.update_layout(
                            height=400,
                            title="策略收益相关性矩阵"
                        )
                        st.plotly_chart(fig_corr, use_container_width=True)

                st.markdown("---")
                st.subheader("📈 组合权重配置")

                if allocation_method == "等权重":
                    weights = equal_weight_allocation(returns_df)
                elif allocation_method == "风险平价":
                    weights = risk_parity_allocation(returns_df)
                elif allocation_method == "夏普加权":
                    weights = optimize_weights_for_sharpe(returns_df)
                else:
                    weights = optimize_weights_for_sharpe(returns_df)

                col_w3, col_w4 = st.columns(2)
                with col_w3:
                    st.markdown("**权重分配:**")
                    for strat_name, weight in sorted(weights.items(), key=lambda x: -x[1]):
                        pct = weight * 100
                        st.progress(pct / 100, text=f"{strat_name}: {pct:.1f}%")

                with col_w4:
                    portfolio_metrics = calculate_portfolio_metrics(returns_df, weights)

                    st.markdown("**组合绩效指标:**")
                    m1, m2 = st.columns(2)
                    with m1:
                        st.metric("组合总收益率", f"{portfolio_metrics['total_return']:.2%}")
                        st.metric("组合夏普比率", f"{portfolio_metrics['sharpe_ratio']:.2f}")
                    with m2:
                        st.metric("组合最大回撤", f"{portfolio_metrics['max_drawdown']:.2%}")
                        st.metric("组合年化收益", f"{portfolio_metrics['annual_return']:.2%}")

                avg_single_sharpe = np.mean([r["metrics"]["sharpe_ratio"] for r in result_list])
                if portfolio_metrics["sharpe_ratio"] > avg_single_sharpe:
                    improvement = (portfolio_metrics["sharpe_ratio"] - avg_single_sharpe) / abs(avg_single_sharpe) * 100
                    st.success(f"✅ 组合夏普比率相比平均单策略提升 {improvement:.1f}%")
                else:
                    st.info("ℹ️ 组合夏普比率略低于最优单策略，但组合通常有更好的稳定性")

                st.markdown("---")
                st.subheader("📉 组合收益曲线")

                portfolio_returns = pd.Series(0.0, index=returns_df.index)
                for strat_name, weight in weights.items():
                    if strat_name in returns_df.columns:
                        portfolio_returns += returns_df[strat_name] * weight

                cum_portfolio = (1 + portfolio_returns).cumprod()
                cum_benchmark = (1 + returns_df.mean(axis=1)).cumprod()

                fig_combine = make_subplots(
                    rows=2,
                    cols=1,
                    shared_xaxes=True,
                    vertical_spacing=0.05,
                    subplot_titles=("累计收益", "每日收益"),
                    row_heights=[0.7, 0.3]
                )

                for strat_name in selected_strategies:
                    cum_strat = (1 + returns_df[strat_name]).cumprod()
                    fig_combine.add_trace(
                        go.Scatter(
                            x=cum_strat.index,
                            y=cum_strat,
                            name=strat_name,
                            mode="lines",
                            line=dict(width=1)
                        ),
                        row=1,
                        col=1
                    )

                fig_combine.add_trace(
                    go.Scatter(
                        x=cum_portfolio.index,
                        y=cum_portfolio,
                        name="组合",
                        mode="lines",
                        line=dict(color="black", width=3)
                    ),
                    row=1,
                    col=1
                )

                fig_combine.add_trace(
                    go.Bar(
                        x=portfolio_returns.index,
                        y=portfolio_returns,
                        name="组合收益",
                        marker_color="lightblue"
                    ),
                    row=2,
                    col=1
                )

                fig_combine.update_layout(
                    height=600,
                    showlegend=True,
                    template="plotly_white"
                )

                st.plotly_chart(fig_combine, use_container_width=True)

            except Exception as e:
                st.error(f"组合回测失败: {str(e)}")
                import traceback
                st.code(traceback.format_exc())
