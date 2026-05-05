from __future__ import annotations

from datetime import datetime
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from src.strategy import get_all_strategies
from src.strategy.base import BaseStrategy
from src.data_fetch import get_price_data
from ui.components import render_updated_at


def render_strategy_market_page() -> None:
    """战法超市页面"""
    st.header("📚 战法超市")
    render_updated_at()
    
    # 获取所有策略
    strategies = get_all_strategies()
    
    if not strategies:
        st.info("暂无策略")
        return
    
    # 策略分类
    categories = list({s.category for s in strategies})
    categories.insert(0, "全部")
    
    col1, col2, col3 = st.columns([1, 1, 2])
    
    with col1:
        category_filter = st.selectbox("策略分类", categories, key="sm_category_filter")
    
    with col2:
        symbol = st.selectbox(
            "交易标的",
            ["512690.SS", "510300.SS", "515180.SS", "512480.SS", "159915.SZ"],
            index=0,
            key="sm_symbol"
        )
    
    with col3:
        col_start, col_end = st.columns(2)
        with col_start:
            start_date = st.date_input("开始日期", value=datetime(2023, 1, 1), key="strategy_market_start_date")
        with col_end:
            end_date = st.date_input("结束日期", value=datetime.now(), key="strategy_market_end_date")
    
    if category_filter != "全部":
        strategies = [s for s in strategies if s.category == category_filter]
    
    st.markdown("---")
    
    strategy_names = [s.name for s in strategies]
    selected_index = st.selectbox("选择策略", strategy_names, index=0, key="sm_selected_strategy")
    
    selected_strategy = None
    for s in strategies:
        if s.name == selected_index:
            selected_strategy = s
            break
    
    if selected_strategy is None:
        return
    
    st.markdown(f"### {selected_strategy.name}")
    st.markdown(f"**{selected_strategy.category}** | {selected_strategy.description}")
    
    # 参数配置
    st.markdown("#### 策略参数")
    params = {}
    
    for p in selected_strategy.parameters:
        if p.type == "int":
            params[p.name] = st.slider(
                p.description,
                min_value=int(p.min_value) if p.min_value else 1,
                max_value=int(p.max_value) if p.max_value else 100,
                value=int(p.default),
                key=f"sm_slider_{p.name}"
            )
        elif p.type == "float":
            params[p.name] = st.number_input(
                p.description,
                min_value=float(p.min_value) if p.min_value else 0.0,
                max_value=float(p.max_value) if p.max_value else 1000.0,
                value=float(p.default),
                step=0.1,
                key=f"sm_input_{p.name}"
            )
        elif p.type == "bool":
            params[p.name] = st.checkbox(p.description, value=p.default, key=f"sm_checkbox_{p.name}")
    
    # 开始回测
    if st.button("🚀 回测策略", type="primary", use_container_width=True):
        with st.spinner("正在回测..."):
            try:
                # 获取数据
                df = get_price_data(
                    symbol=symbol,
                    start=start_date.strftime("%Y-%m-%d"),
                    end=end_date.strftime("%Y-%m-%d"),
                    source="finshare"
                )
                
                if df.empty:
                    st.error("未获取到数据")
                    return
                
                # 运行策略
                result = selected_strategy().generate_signals(df, params)
                
                # 显示回测结果
                st.markdown("---")
                st.subheader("📊 回测结果")
                
                # 指标卡片
                metrics = result.metrics
                col1, col2, col3, col4 = st.columns(4)
                
                with col1:
                    st.metric("总收益率", f"{metrics['total_return']:.2%}", 
                             delta=f"{metrics['excess_return']:.2%} (超额)")
                with col2:
                    st.metric("夏普比率", f"{metrics['sharpe_ratio']:.2f}")
                with col3:
                    st.metric("最大回撤", f"{metrics['max_drawdown']:.2%}")
                with col4:
                    st.metric("胜率", f"{metrics['win_rate']:.2%}")
                
                col5, col6 = st.columns(2)
                with col5:
                    st.metric("总交易次数", metrics["total_trades"])
                with col6:
                    st.metric("盈利/亏损", f"{metrics['winning_trades']}/{metrics['losing_trades']}")
                
                # 绘图
                st.markdown("---")
                st.subheader("📈 收益曲线")
                
                # 计算累计收益
                plot_df = result.signals.copy()
                plot_df["benchmark_return"] = plot_df["Close"].pct_change()
                plot_df["strategy_return"] = plot_df["position"].shift(1) * plot_df["benchmark_return"]
                plot_df["benchmark_cum"] = (1 + plot_df["benchmark_return"]).cumprod()
                plot_df["strategy_cum"] = (1 + plot_df["strategy_return"]).cumprod()
                
                fig = make_subplots(
                    rows=2,
                    cols=1,
                    shared_xaxes=True,
                    vertical_spacing=0.05,
                    subplot_titles=("累计收益", "持仓"),
                    row_heights=[0.7, 0.3]
                )
                
                # 收益曲线
                fig.add_trace(
                    go.Scatter(
                        x=plot_df.index,
                        y=plot_df["strategy_cum"],
                        name="策略收益",
                        line=dict(color="#1f77b4", width=2)
                    ),
                    row=1,
                    col=1
                )
                fig.add_trace(
                    go.Scatter(
                        x=plot_df.index,
                        y=plot_df["benchmark_cum"],
                        name="基准收益",
                        line=dict(color="#7f7f7f", width=1, dash="dash")
                    ),
                    row=1,
                    col=1
                )
                
                # 持仓
                fig.add_trace(
                    go.Scatter(
                        x=plot_df.index,
                        y=plot_df["position"],
                        name="持仓",
                        line=dict(color="#2ca02c", width=2),
                        fill="tozeroy"
                    ),
                    row=2,
                    col=1
                )
                
                fig.update_layout(
                    height=600,
                    showlegend=True,
                    template="plotly_white"
                )
                
                st.plotly_chart(fig, use_container_width=True)
                
                # 显示信号数据
                st.markdown("---")
                st.subheader("📋 信号详情")
                st.dataframe(plot_df.tail(100), use_container_width=True)
                
            except Exception as e:
                st.error(f"回测失败: {str(e)}")
