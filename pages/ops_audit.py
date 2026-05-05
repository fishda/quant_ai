from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from services.audit_service import list_audit_events
from services.ops_audit_service import (
    correlation_analysis,
    drawdown_analysis,
    returns_distribution,
    volatility_analysis,
    Sharpe_ratio_analysis,
    value_at_risk_analysis,
    beta_analysis,
)
from services.stock_picker_service import get_stock_name


def _render_style() -> None:
    """Render custom CSS styles for better UI/UX."""
    st.markdown(
        """
<style>
    .main-header {
        font-size: 2rem;
        font-weight: 600;
        color: #1f77b4;
        padding: 10px 0;
        border-bottom: 2px solid #e0e0e0;
        margin-bottom: 1rem;
    }
    .card {
        background: #ffffff;
        border-radius: 10px;
        padding: 20px;
        margin-bottom: 15px;
        box-shadow: 0 2px 8px rgba(0,0,0,0.08);
        border: 1px solid #e0e0e0;
    }
    .metric-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white;
        border-radius: 10px;
        padding: 15px;
        text-align: center;
    }
    .metric-card.red {
        background: linear-gradient(135deg, #ff6b6b 0%, #ee5a24 100%);
    }
    .metric-card.green {
        background: linear-gradient(135deg, #27ae60 0%, #2ecc71 100%);
    }
    .metric-card.blue {
        background: linear-gradient(135deg, #3498db 0%, #2980b9 100%);
    }
    .metric-card.orange {
        background: linear-gradient(135deg, #ff9f43 0%, #f368e0 100%);
    }
    .metric-value {
        font-size: 1.8rem;
        font-weight: bold;
        margin: 5px 0;
    }
    .metric-label {
        font-size: 0.85rem;
        opacity: 0.9;
    }
    .analysis-section {
        background: #fafafa;
        border-radius: 12px;
        padding: 20px;
        margin: 10px 0;
        border: 1px solid #e8e8e8;
    }
    .success-box {
        background: #d4edda;
        border-left: 5px solid #28a745;
        padding: 12px 16px;
        border-radius: 4px;
        margin: 10px 0;
    }
    .info-box {
        background: #d1ecf1;
        border-left: 5px solid #17a2b8;
        padding: 12px 16px;
        border-radius: 4px;
        margin: 10px 0;
    }
    .stMetric [data-testid="stMetricValue"] {
        font-size: 1.5rem;
        font-weight: 600;
    }
</style>
""",
        unsafe_allow_html=True,
    )


def _render_stats_overview() -> None:
    """Render quick stats overview at the top."""
    st.markdown('<div class="main-header">📊 运维分析概览</div>', unsafe_allow_html=True)

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric("📊 分析工具", "7", "各种金融分析")
    with col2:
        st.metric("📈 支持标的", "4", "512690/510300/515180/512480")
    with col3:
        st.metric("⏳ 最大周期", "2年", "730天")
    with col4:
        st.metric("⚡ 响应速度", "<1s", "实时计算")


def render_ops_audit_page() -> None:
    """数据分析与运维审计页面（迁移自原数据分析页，后续扩展审计能力）。"""
    _render_style()
    _render_stats_overview()

    # Page metadata
    st.markdown(
        f'<div style="padding: 10px 0; color: #666;">页面刷新时间: {datetime.now().strftime("%H:%M:%S")}</div>',
        unsafe_allow_html=True,
    )

    # Audit events section
    st.subheader("📜 审计事件流")
    audit_rows = list_audit_events(limit=200)
    if not audit_rows:
        st.info("暂无审计事件。执行交易控制、回测任务或风控规则变更后会出现记录。")
    else:
        show = pd.DataFrame(audit_rows)
        st.dataframe(
            show[
                [
                    "timestamp",
                    "event_type",
                    "action",
                    "actor",
                    "reason",
                    "event_id",
                ]
            ],
            use_container_width=True,
            height=260,
        )
        st.download_button(
            "导出审计日志(JSON)",
            data=show.to_json(orient="records", force_ascii=False, indent=2),
            file_name=f"audit_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
            mime="application/json",
            key="audit_export",
        )

    # Data import section
    st.subheader("📁 数据导入")
    uploaded_file = st.file_uploader("上传CSV数据文件", type=["csv"], key="data_import")
    if uploaded_file is not None:
        df = pd.read_csv(uploaded_file)
        st.success(f"✅ 成功加载 {len(df)} 行数据")
        st.dataframe(df.head(10), use_container_width=True)

    # Analysis tools section
    st.markdown("---")
    st.subheader("🔧 分析工具")
    analysis_type = st.selectbox(
        "选择分析类型",
        ["相关性分析", "波动率分析", "收益分布", "回撤分析", "夏普比率", "风险价值", "贝塔分析"],
        key="analysis_type_selector",
    )

    # Render selected analysis
    if analysis_type == "相关性分析":
        _render_correlation_analysis()
    elif analysis_type == "波动率分析":
        _render_volatility_analysis()
    elif analysis_type == "收益分布":
        _render_returns_distribution()
    elif analysis_type == "回撤分析":
        _render_drawdown_analysis()
    elif analysis_type == "夏普比率":
        _render_sharpe_ratio_analysis()
    elif analysis_type == "风险价值":
        _render_var_analysis()
    elif analysis_type == "贝塔分析":
        _render_beta_analysis()


def _render_section_header(title: str, icon: str = "📊") -> None:
    """Render section header with consistent styling."""
    st.markdown(f"---\n#### {icon} {title}", unsafe_allow_html=True)


def _render_correlation_analysis() -> None:
    """Render correlation analysis panel."""
    _render_section_header("相关性分析", "📊")
    symbol_options = [
        ("512690.SS - 国泰中证证券公司ETF", "512690.SS"),
        ("510300.SS - 华泰柏瑞沪深300ETF", "510300.SS"),
        ("515180.SS - 易方达中证红利ETF", "515180.SS"),
        ("512480.SS - 国联安中证半导体ETF", "512480.SS"),
    ]
    symbol_display = [s[0] for s in symbol_options]
    symbol_map = {s[0]: s[1] for s in symbol_options}

    col1, col2 = st.columns(2)
    with col1:
        selected1 = st.selectbox("标的1", symbol_display, index=0, key="corr_sym1")
        symbol1 = symbol_map[selected1]
    with col2:
        selected2 = st.selectbox("标的2", symbol_display, index=1, key="corr_sym2")
        symbol2 = symbol_map[selected2]

    days = st.slider("分析周期(天)", 30, 252, 90, key="corr_days")

    if st.button("计算相关性", key="calc_corr"):
        with st.spinner("正在计算..."):
            result = correlation_analysis(symbol1, symbol2, days)

        if "error" in result:
            st.error(f"❌ {result['error']}")
            return

        # Display results with styled cards
        st.subheader("分析结果")
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown(
                f'<div class="metric-card blue"><div class="metric-value">{result["correlation"]:.4f}</div>'
                f'<div class="metric-label">相关系数</div></div>',
                unsafe_allow_html=True,
            )
        with c2:
            st.markdown(
                f'<div class="metric-card"><div class="metric-value">{result["data_points"]}</div>'
                f'<div class="metric-label">数据点</div></div>',
                unsafe_allow_html=True,
            )
        corr_color = "green" if abs(result["correlation"]) >= 0.5 else "red"
        with c3:
            st.markdown(
                f'<div class="metric-card {corr_color}"><div class="metric-value">{result["corr_interpretation"]}</div>'
                f'<div class="metric-label">相关程度</div></div>',
                unsafe_allow_html=True,
            )

        # Result summary box
        if abs(result["correlation"]) >= 0.5:
            st.markdown(
                f'<div class="success-box">📈 <strong>{symbol1}</strong> 与 <strong>{symbol2}</strong> 存在{result["corr_interpretation"]}</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f'<div class="info-box">📊 <strong>{symbol1}</strong> 与 <strong>{symbol2}</strong> {result["corr_interpretation"]}</div>',
                unsafe_allow_html=True,
            )

        # Load and cache prices
        prices = _load_price_series_for_corr([symbol1, symbol2], result.get("start", ""))

        # Correlation matrix and scatter plot
        if len(prices) >= 2:
            _create_correlation_charts(prices, symbol1, symbol2)


def _create_correlation_charts(prices: dict, symbol1: str, symbol2: str) -> None:
    """Create correlation matrix and scatter plots."""
    common_idx = prices[symbol1].index.intersection(prices[symbol2].index)
    ret1 = prices[symbol1].loc[common_idx].pct_change().dropna()
    ret2 = prices[symbol2].loc[common_idx].pct_change().dropna()

    # Correlation matrix
    corr_df = pd.DataFrame({"Symbol1": ret1, "Symbol2": ret2}).corr()

    fig = px.imshow(
        corr_df,
        text_auto=True,
        aspect="auto",
        color_continuous_scale="RdBu",
        title=f"{symbol1} vs {symbol2} 相关性矩阵",
        zmin=-1, zmax=1,
        height=400
    )
    st.plotly_chart(fig, use_container_width=True)

    # Scatter plot with 2D histogram
    scatter_df = pd.DataFrame({symbol1: ret1, symbol2: ret2}).dropna()

    fig = go.Figure()
    fig.add_trace(go.Histogram2dContour(
        x=scatter_df[symbol1], y=scatter_df[symbol2],
        colorscale="Blues", contours=dict(coloring="heatmap"))
    )
    fig.add_trace(go.Scatter(x=scatter_df[symbol1], y=scatter_df[symbol2],
                             mode="markers", name="回报率", marker=dict(size=5, opacity=0.6)))
    fig.update_layout(
        title=f"{symbol1} vs {symbol2} 散点图",
        xaxis_title=f"{symbol1} 日回报率",
        yaxis_title=f"{symbol2} 日回报率",
        height=450
    )
    st.plotly_chart(fig, use_container_width=True)


def _load_price_series_for_corr(symbols: list[str], start: str = "") -> dict[str, pd.Series]:
    """Load price series for correlation analysis."""
    from src.data_fetch import get_price_data

    end = datetime.now().strftime("%Y-%m-%d")
    if not start:
        start = pd.date_range(end=end, periods=2, freq="-90D")[0].strftime("%Y-%m-%d")

    prices = {}
    for sym in symbols:
        try:
            df = get_price_data(sym, start, end, source="finshare")
            prices[sym] = df["Close"].dropna()
        except Exception:
            continue
    return prices


def _render_volatility_analysis() -> None:
    """Render volatility analysis panel."""
    _render_section_header("波动率分析", "📉")
    symbol_options = [
        ("512690.SS - 国泰中证证券公司ETF", "512690.SS"),
        ("510300.SS - 华泰柏瑞沪深300ETF", "510300.SS"),
        ("515180.SS - 易方达中证红利ETF", "515180.SS"),
        ("512480.SS - 国联安中证半导体ETF", "512480.SS"),
    ]
    symbol_display = [s[0] for s in symbol_options]
    symbol_map = {s[0]: s[1] for s in symbol_options}

    selected = st.selectbox("选择标的", symbol_display, index=0, key="vol_sym")
    symbol = symbol_map[selected]
    window = st.slider("波动窗口(日)", 5, 60, 20, key="vol_window")
    days = st.slider("分析周期(天)", 60, 365, 120, key="vol_days")

    if st.button("计算波动率", key="calc_vol"):
        with st.spinner("正在计算..."):
            result = volatility_analysis(symbol, window, days)

        if "error" in result:
            st.error(f"❌ {result['error']}")
            return

        st.subheader("分析结果")
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            vol_color = "red" if result["current_volatility"] > 0.15 else "blue"
            st.markdown(
                f'<div class="metric-card {vol_color}"><div class="metric-value">{result["current_volatility"]:.2%}</div>'
                f'<div class="metric-label">当前波动率</div></div>',
                unsafe_allow_html=True,
            )
        with c2:
            st.markdown(
                f'<div class="metric-card blue"><div class="metric-value">{result["recent_volatility"]:.2%}</div>'
                f'<div class="metric-label">近期波动率</div></div>',
                unsafe_allow_html=True,
            )
        with c3:
            trend_color = "red" if result["regime"] == "波动上升" else "green"
            st.markdown(
                f'<div class="metric-card {trend_color}"><div class="metric-value">{result["regime"]}</div>'
                f'<div class="metric-label">波动趋势</div></div>',
                unsafe_allow_html=True,
            )
        with c4:
            st.markdown(
                f'<div class="metric-card"><div class="metric-value">{result.get("gvidx_index", 0)}</div>'
                f'<div class="metric-label">GVIDX指数</div></div>',
                unsafe_allow_html=True,
            )

        # Volatility chart
        try:
            import json
            price_series = pd.Series(json.loads(result["price_series"]))
            vol_series = pd.Series(json.loads(result["volatility_series"]))

            fig = make_subplots(rows=2, cols=1, shared_xaxes=True,
                               subplot_titles=["收盘价", f"{window}日波动率"],
                               vertical_spacing=0.1, height=600)
            fig.add_trace(go.Scatter(x=price_series.index, y=price_series.values,
                                    name="收盘价", line=dict(color="#1f77b4", width=2)), row=1, col=1)
            fig.add_trace(go.Scatter(x=vol_series.index, y=vol_series.values * 100,
                                    name="波动率(%)", line=dict(color="#ff7f0e", width=2)), row=2, col=1)
            fig.update_layout(showlegend=False)
            st.plotly_chart(fig, use_container_width=True)
        except Exception:
            st.info("价格数据暂不可用")


def _render_returns_distribution() -> None:
    """Render returns distribution panel."""
    _render_section_header("收益分布分析", "📈")
    symbol_options = [
        ("512690.SS - 国泰中证证券公司ETF", "512690.SS"),
        ("510300.SS - 华泰柏瑞沪深300ETF", "510300.SS"),
        ("515180.SS - 易方达中证红利ETF", "515180.SS"),
        ("512480.SS - 国联安中证半导体ETF", "512480.SS"),
    ]
    symbol_display = [s[0] for s in symbol_options]
    symbol_map = {s[0]: s[1] for s in symbol_options}

    selected = st.selectbox("选择标的", symbol_display, index=0, key="dist_sym")
    symbol = symbol_map[selected]
    days = st.slider("分析周期(天)", 60, 1000, 252, key="dist_days")

    if st.button("计算分布", key="calc_dist"):
        with st.spinner("正在计算..."):
            result = returns_distribution(symbol, days)

        if "error" in result:
            st.error(f"❌ {result['error']}")
            return

        st.subheader("分布统计")
        # First row
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.markdown(
                f'<div class="metric-card"><div class="metric-value">{result["mean_daily_return"]:.4f}</div>'
                f'<div class="metric-label">日均回报</div></div>',
                unsafe_allow_html=True,
            )
        with c2:
            ret_color = "green" if result["annualized_return"] > 0 else "red"
            st.markdown(
                f'<div class="metric-card {ret_color}"><div class="metric-value">{result["annualized_return"]:.2%}</div>'
                f'<div class="metric-label">年化回报</div></div>',
                unsafe_allow_html=True,
            )
        with c3:
            st.markdown(
                f'<div class="metric-card blue"><div class="metric-value">{result["annualized_volatility"]:.2%}</div>'
                f'<div class="metric-label">年化波动</div></div>',
                unsafe_allow_html=True,
            )
        with c4:
            st.markdown(
                f'<div class="metric-card"><div class="metric-value">{result["n_obs"]}</div>'
                f'<div class="metric-label">观测次数</div></div>',
                unsafe_allow_html=True,
            )

        # Second row
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.markdown(
                f'<div class="metric-card"><div class="metric-value">{result["skewness"]:.4f}</div>'
                f'<div class="metric-label">偏度</div></div>',
                unsafe_allow_html=True,
            )
        with c2:
            st.markdown(
                f'<div class="metric-card"><div class="metric-value">{result["kurtosis"]:.4f}</div>'
                f'<div class="metric-label">峰度</div></div>',
                unsafe_allow_html=True,
            )
        with c3:
            st.markdown(
                f'<div class="metric-card red"><div class="metric-value">{result["var_95_daily"]:.2%}</div>'
                f'<div class="metric-label">VaR 95%</div></div>',
                unsafe_allow_html=True,
            )
        with c4:
            st.markdown(
                f'<div class="metric-card red"><div class="metric-value">{result["var_99_daily"]:.2%}</div>'
                f'<div class="metric-label">VaR 99%</div></div>',
                unsafe_allow_html=True,
            )

        # histogram
        import json
        returns = pd.Series(json.loads(result["returns_series"]))

        fig = go.Figure()
        fig.add_trace(go.Histogram(x=returns, nbins=result["hist_bins"],
                                  name="收益分布", marker_color="steelblue", opacity=0.7))
        fig.add_vline(x=result["mean_daily_return"], line_dash="dash",
                     line_color="red", annotation_text="均值")
        fig.add_vline(x=result["ci_95_lower"], line_dash="dot",
                     line_color="gray", annotation_text="95%下限")
        fig.add_vline(x=result["ci_95_upper"], line_dash="dot",
                     line_color="gray", annotation_text="95%上限")
        fig.update_layout(
            title=f"{symbol} 日收益率分布",
            xaxis_title="收益率",
            yaxis_title="频次",
            height=500
        )
        st.plotly_chart(fig, use_container_width=True)


def _render_sharpe_ratio_analysis() -> None:
    """Render Sharpe ratio analysis panel."""
    _render_section_header("夏普比率分析", "🏆")
    symbol_options = [
        ("512690.SS - 国泰中证证券公司ETF", "512690.SS"),
        ("510300.SS - 华泰柏瑞沪深300ETF", "510300.SS"),
        ("515180.SS - 易方达中证红利ETF", "515180.SS"),
        ("512480.SS - 国联安中证半导体ETF", "512480.SS"),
    ]
    symbol_display = [s[0] for s in symbol_options]
    symbol_map = {s[0]: s[1] for s in symbol_options}

    selected = st.selectbox("选择标的", symbol_display, index=0, key="sharpe_sym")
    symbol = symbol_map[selected]
    days = st.slider("分析周期(天)", 60, 504, 252, key="sharpe_days")
    risk_free = st.slider("无风险利率(%)", 0.0, 5.0, 2.0, 0.1, key="sharpe_rf") / 100

    if st.button("计算夏普比率", key="calc_sharpe"):
        with st.spinner("正在计算..."):
            result = Sharpe_ratio_analysis(symbol, days, risk_free)

        if "error" in result:
            st.error(f"❌ {result['error']}")
            return

        st.subheader("分析结果")
        c1, c2, c3 = st.columns(3)
        with c1:
            sharpe_color = "green" if result["sharpe_ratio"] > 1 else ("orange" if result["sharpe_ratio"] > 0 else "red")
            st.markdown(
                f'<div class="metric-card {sharpe_color}"><div class="metric-value">{result["sharpe_ratio"]:.4f}</div>'
                f'<div class="metric-label">夏普比率</div></div>',
                unsafe_allow_html=True,
            )
        with c2:
            st.markdown(
                f'<div class="metric-card blue"><div class="metric-value">{result["sortino_ratio"]:.4f}</div>'
                f'<div class="metric-label">索提诺比率</div></div>',
                unsafe_allow_html=True,
            )
        with c3:
            st.markdown(
                f'<div class="metric-card"><div class="metric-value">{result["win_rate"]:.2%}</div>'
                f'<div class="metric-label">胜率</div></div>',
                unsafe_allow_html=True,
            )

        c1, c2, c3 = st.columns(3)
        with c1:
            st.metric("日均回报", f"{result['mean_daily_return']:.4f}")
        with c2:
            ret_color = "green" if result["annualized_return"] > 0 else "red"
            st.metric("年化回报", f"{result['annualized_return']:.2%}")
        with c3:
            st.metric("年化波动", f"{result['annualized_volatility']:.2%}")


def _render_var_analysis() -> None:
    """Render Value at Risk analysis panel."""
    _render_section_header("风险价值(VaR)分析", "⚠️")
    symbol_options = [
        ("512690.SS - 国泰中证证券公司ETF", "512690.SS"),
        ("510300.SS - 华泰柏瑞沪深300ETF", "510300.SS"),
        ("515180.SS - 易方达中证红利ETF", "515180.SS"),
        ("512480.SS - 国联安中证半导体ETF", "512480.SS"),
    ]
    symbol_display = [s[0] for s in symbol_options]
    symbol_map = {s[0]: s[1] for s in symbol_options}

    selected = st.selectbox("选择标的", symbol_display, index=0, key="var_sym")
    symbol = symbol_map[selected]
    days = st.slider("分析周期(天)", 90, 504, 252, key="var_days")

    if st.button("计算风险价值", key="calc_var"):
        with st.spinner("正在计算..."):
            result = value_at_risk_analysis(symbol, days)

        if "error" in result:
            st.error(f"❌ {result['error']}")
            return

        st.subheader("分析结果")
        c1, c2 = st.columns(2)
        with c1:
            st.metric("观测次数", result["n_observations"])
        with c2:
            st.metric("日均回报", f"{result['mean_return']:.4f}")

        st.subheader("VaR 和 ES")
        for level in result.get("confidence_levels", [0.95, 0.99]):
            var_key = f"VaR_{int(level*100)}"
            es_key = f"ES_{int(level*100)}"
            if var_key in result.get("results", {}):
                c1, c2 = st.columns(2)
                with c1:
                    st.markdown(
                        f'<div class="metric-card red"><div class="metric-value">{result["results"][var_key]["value_daily"]*100:.2%}</div>'
                        f'<div class="metric-label">{level*100:.0f}% VaR</div></div>',
                        unsafe_allow_html=True,
                    )
                with c2:
                    st.markdown(
                        f'<div class="metric-card orange"><div class="metric-value">{result["results"][es_key]["value_daily"]*100:.2%}</div>'
                        f'<div class="metric-label">{level*100:.0f}% ES</div></div>',
                        unsafe_allow_html=True,
                    )


def _render_beta_analysis() -> None:
    """Render beta analysis panel."""
    _render_section_header("贝塔分析", "📈")
    symbol_options = [
        ("512690.SS - 国泰中证证券公司ETF", "512690.SS"),
        ("510300.SS - 华泰柏瑞沪深300ETF", "510300.SS"),
        ("515180.SS - 易方达中证红利ETF", "515180.SS"),
        ("512480.SS - 国联安中证半导体ETF", "512480.SS"),
    ]
    symbol_display = [s[0] for s in symbol_options]
    symbol_map = {s[0]: s[1] for s in symbol_options}

    selected = st.selectbox("选择标的", symbol_display, index=0, key="beta_sym")
    symbol = symbol_map[selected]
    benchmark_options = [
        ("510300.SS - 华泰柏瑞沪深300ETF", "510300.SS"),
        ("512690.SS - 国泰中证证券公司ETF", "512690.SS"),
        ("515180.SS - 易方达中证红利ETF", "515180.SS"),
    ]
    benchmark_display = [b[0] for b in benchmark_options]
    benchmark_map = {b[0]: b[1] for b in benchmark_options}
    selected_bench = st.selectbox("选择基准", benchmark_display, index=0, key="beta_bench")
    benchmark = benchmark_map[selected_bench]
    days = st.slider("分析周期(天)", 60, 504, 252, key="beta_days")

    if st.button("计算贝塔", key="calc_beta"):
        with st.spinner("正在计算..."):
            result = beta_analysis(symbol, benchmark, days)

        if "error" in result:
            st.error(f"❌ {result['error']}")
            return

        st.subheader("分析结果")
        c1, c2, c3 = st.columns(3)
        with c1:
            beta_color = "green" if result["beta"] > 1 else ("orange" if result["beta"] > 0 else "red")
            st.markdown(
                f'<div class="metric-card {beta_color}"><div class="metric-value">{result["beta"]:.4f}</div>'
                f'<div class="metric-label">贝塔系数</div></div>',
                unsafe_allow_html=True,
            )
        with c2:
            st.markdown(
                f'<div class="metric-card blue"><div class="metric-value">{result["r_squared"]:.4f}</div>'
                f'<div class="metric-label">R-squared</div></div>',
                unsafe_allow_html=True,
            )
        with c3:
            alpha_color = "green" if result["alpha"] > 0 else "red"
            st.markdown(
                f'<div class="metric-card {alpha_color}"><div class="metric-value">{result["alpha"]:.4f}</div>'
                f'<div class="metric-label">阿尔法</div></div>',
                unsafe_allow_html=True,
            )

        c1, c2 = st.columns(2)
        with c1:
            st.metric("相关性", f"{result['correlation']:.4f}")
        with c2:
            st.metric("观测次数", result["n_observations"])


def _render_drawdown_analysis() -> None:
    """Render drawdown analysis panel."""
    _render_section_header("回撤分析", "☠️")
    symbol_options = [
        ("512690.SS - 国泰中证证券公司ETF", "512690.SS"),
        ("510300.SS - 华泰柏瑞沪深300ETF", "510300.SS"),
        ("515180.SS - 易方达中证红利ETF", "515180.SS"),
        ("512480.SS - 国联安中证半导体ETF", "512480.SS"),
    ]
    symbol_display = [s[0] for s in symbol_options]
    symbol_map = {s[0]: s[1] for s in symbol_options}

    selected = st.selectbox("选择标的", symbol_display, index=0, key="dd_sym")
    symbol = symbol_map[selected]
    days = st.slider("分析周期(天)", 90, 730, 365, key="dd_days")

    if st.button("计算回撤", key="calc_dd"):
        with st.spinner("正在计算..."):
            result = drawdown_analysis(symbol, days)

        if "error" in result:
            st.error(f"❌ {result['error']}")
            return

        st.subheader("回撤指标")
        c1, c2, c3 = st.columns(3)
        dd_color = "red" if result["max_drawdown"] > 0.15 else "orange"
        with c1:
            st.markdown(
                f'<div class="metric-card {dd_color}"><div class="metric-value">{result["max_drawdown"]:.2%}</div>'
                f'<div class="metric-label">最大回撤</div></div>',
                unsafe_allow_html=True,
            )
        with c2:
            curr_dd_color = "red" if result["current_drawdown"] < -0.1 else "blue"
            st.markdown(
                f'<div class="metric-card {curr_dd_color}"><div class="metric-value">{result["current_drawdown"]:.2%}</div>'
                f'<div class="metric-label">当前回撤</div></div>',
                unsafe_allow_html=True,
            )
        with c3:
            st.markdown(
                f'<div class="metric-card"><div class="metric-value">{result["recovery_status"]}</div>'
                f'<div class="metric-label">回撤状态</div></div>',
                unsafe_allow_html=True,
            )

        c1, c2 = st.columns(2)
        with c1:
            st.metric("Peak日期", result["peak_date"][:10])
        with c2:
            st.metric("恢复天数", result["recovery_days"])

        # Drawdown chart
        import json
        dd_series = pd.Series(json.loads(result["drawdown_series"]))

        fig = go.Figure()
        fig.add_trace(go.Scatter(x=dd_series.index, y=dd_series.values * 100,
                                name="回撤%", fill="tozeroy", line=dict(color="red", width=2)))
        fig.add_hline(y=-10, line_dash="dash", line_color="orange",
                     annotation_text="-10%警戒线")
        fig.add_hline(y=-20, line_dash="dot", line_color="red",
                     annotation_text="-20%止损线")
        fig.update_layout(
            title=f"{symbol} 回撤曲线",
            xaxis_title="日期",
            yaxis_title="回撤%",
            height=500,
            yaxis_tickformat=".1f%"
        )
        st.plotly_chart(fig, use_container_width=True)
