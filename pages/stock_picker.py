from __future__ import annotations

import pandas as pd
import streamlit as st
from services.stock_picker_service import (
    get_available_pools,
    screen_stocks,
    screen_momentum_stocks,
    get_stock_name,
)
from ui.components import render_updated_at


def render_stock_picker_page() -> None:
    """智能选股中心页面"""
    st.header("🎯 智能选股中心")
    render_updated_at()

    tab1, tab2 = st.tabs(["📊 技术筛选", "🚀 动量选股"])

    with tab1:
        render_technical_screening_tab()

    with tab2:
        render_momentum_screening_tab()


def render_technical_screening_tab() -> None:
    """技术筛选 Tab"""
    with st.sidebar:
        st.markdown("### 📊 选股参数")

        pool_names = get_available_pools() + ["自定义"]
        pool_name = st.selectbox(
            "股票池",
            options=pool_names,
            index=pool_names.index("热门ETF"),
            key="tech_pool"
        )

        custom_symbols = ""
        if pool_name == "自定义":
            custom_symbols = st.text_area(
                "自定义标的（逗号分隔）",
                value="510300.SS,512690.SS,515180.SS",
                help="输入标的代码，多个用英文逗号分隔",
                key="tech_custom"
            )

        st.markdown("---")
        st.markdown("### 🔍 技术面筛选")

        min_price = st.number_input("最低价格", value=0.0, step=0.1, key="tech_min_price")
        max_price = st.number_input("最高价格", value=1000.0, step=0.1, key="tech_max_price")

        col1, col2 = st.columns(2)
        with col1:
            min_rsi = st.number_input("最低 RSI", value=0, min_value=0, max_value=100, key="tech_min_rsi")
        with col2:
            max_rsi = st.number_input("最高 RSI", value=100, min_value=0, max_value=100, key="tech_max_rsi")

        st.markdown("#### 技术形态")
        require_ma5_above_ma20 = st.checkbox("MA5 > MA20", value=False, key="tech_ma5_above_ma20")
        require_price_above_ma20 = st.checkbox("价格 > MA20", value=False, key="tech_price_above_ma20")
        require_macd_positive = st.checkbox("MACD 柱 > 0", value=False, key="tech_macd_positive")

        min_vol_ratio = st.slider("最小量比", 0.0, 5.0, 0.0, 0.1, key="tech_vol_ratio")

        st.markdown("---")
        sort_by = st.selectbox(
            "排序方式",
            options=["综合评分", "涨跌幅", "量比", "RSI"],
            index=0,
            key="tech_sort"
        )

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        start_button = st.button(
            "🚀 开始选股",
            type="primary",
            use_container_width=True,
            key="tech_start"
        )

    if start_button:
        with st.spinner("正在扫描股票池，请稍候..."):
            try:
                results, errors = screen_stocks(
                    pool_name=pool_name,
                    custom_symbols=custom_symbols,
                    min_price=min_price,
                    max_price=max_price,
                    min_rsi=min_rsi,
                    max_rsi=max_rsi,
                    require_ma5_above_ma20=require_ma5_above_ma20,
                    require_price_above_ma20=require_price_above_ma20,
                    require_macd_positive=require_macd_positive,
                    min_vol_ratio=min_vol_ratio,
                    sort_by=sort_by
                )

                display_results(results, errors, "技术筛选")

            except Exception as e:
                st.error(f"选股失败: {str(e)}")
    else:
        render_tech_help()


def render_momentum_screening_tab() -> None:
    """动量选股 Tab"""
    st.markdown("""
    ### 🚀 动量选股器

    基于技术指标综合评分筛选**未来5日上涨概率大**的股票。

    **评分维度（满分100分）：**
    | 维度 | 权重 | 说明 |
    |------|------|------|
    | 均线多头 | 20分 | MA5 > MA10 > MA20 |
    | 20日动量 | 20分 | 近期趋势向上 |
    | MACD状态 | 25分 | MACD柱正值 + 黄金交叉 |
    | RSI适中 | 20分 | RSI在40-70区间且斜率为正 |
    | 成交量 | 15分 | 量比 > 1.0 |
    """)

    with st.sidebar:
        st.markdown("### 📊 动量选股参数")

        pool_names = get_available_pools() + ["自定义"]
        pool_name = st.selectbox(
            "股票池",
            options=pool_names,
            index=pool_names.index("热门ETF"),
            key="momentum_pool"
        )

        custom_symbols = ""
        if pool_name == "自定义":
            custom_symbols = st.text_area(
                "自定义标的（逗号分隔）",
                value="510300.SS,512690.SS,515180.SS",
                help="输入标的代码，多个用英文逗号分隔",
                key="momentum_custom"
            )

        st.markdown("---")
        st.markdown("### 🎯 选股阈值")

        min_score = st.slider(
            "最小动量评分",
            min_value=0,
            max_value=100,
            value=60,
            help="评分 ≥ 此值的股票才会入选",
            key="momentum_min_score"
        )

        pool_size = st.slider(
            "最大入选数量",
            min_value=5,
            max_value=100,
            value=50,
            help="最多返回的股票数量",
            key="momentum_pool_size"
        )

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        start_button = st.button(
            "🚀 开始动量选股",
            type="primary",
            use_container_width=True,
            key="momentum_start"
        )

    if start_button:
        with st.spinner("正在计算动量评分，请稍候..."):
            try:
                results, errors = screen_momentum_stocks(
                    pool_name=pool_name,
                    custom_symbols=custom_symbols,
                    min_score=min_score,
                    pool_size=pool_size
                )

                if errors:
                    with st.expander("⚠️ 部分标的获取失败"):
                        for err in errors:
                            st.text(err)

                if not results:
                    st.info("没有找到符合条件的标的，请尝试降低最小评分阈值")
                else:
                    st.markdown("---")

                    col1, col2, col3, col4 = st.columns(4)
                    col1.metric("入选股票", len(results))
                    avg_score = sum(r["动量评分"] for r in results) / len(results)
                    col2.metric("平均评分", f"{avg_score:.1f}")
                    high_prob = sum(1 for r in results if float(r["上涨概率"].replace("%", "")) >= 70)
                    col3.metric("高概率(≥70%)", high_prob)
                    avg_pred = sum(float(r["5日预测涨幅"].replace("%", "")) for r in results) / len(results)
                    col4.metric("平均预测涨幅", f"{avg_pred:.2f}%")

                    st.markdown("---")
                    st.subheader("📋 动量选股结果")

                    df = pd.DataFrame(results)
                    df.insert(1, "股票名称", df["标的"].apply(get_stock_name))
                    cols = ["标的", "股票名称"] + [c for c in df.columns if c not in ["标的", "股票名称"]]
                    df = df[cols]

                    def style_momentum_score(val):
                        if isinstance(val, str):
                            val = int(val)
                        if val >= 80:
                            return "color: green; font-weight: bold; background-color: #90EE90"
                        elif val >= 70:
                            return "color: green; font-weight: bold"
                        elif val >= 60:
                            return "color: blue"
                        return "color: orange"

                    def style_up_prob(val):
                        if isinstance(val, str):
                            val = float(val.replace("%", ""))
                        if val >= 80:
                            return "color: green; font-weight: bold"
                        elif val >= 70:
                            return "color: blue"
                        return "color: gray"

                    styled_df = df.style.map(
                        style_momentum_score, subset=["动量评分"]
                    ).map(
                        style_up_prob, subset=["上涨概率"]
                    ).format(
                        {
                            "动量评分": "{:.0f}",
                        }
                    )

                    st.dataframe(styled_df, use_container_width=True)

                    st.session_state["last_momentum_results"] = results

                    st.markdown("---")
                    st.subheader("📎 快速操作")
                    col1, col2 = st.columns(2)
                    with col1:
                        if st.button("💾 导出结果 (CSV)", use_container_width=True, key="momentum_export"):
                            csv = df.to_csv(index=False, encoding="utf-8-sig")
                            st.download_button(
                                label="📥 点击下载",
                                data=csv,
                                file_name="momentum_stock_results.csv",
                                mime="text/csv"
                            )
                    with col2:
                        if st.button("🔄 刷新结果", use_container_width=True, key="momentum_refresh"):
                            st.rerun()

            except Exception as e:
                st.error(f"动量选股失败: {str(e)}")
                import traceback
                st.code(traceback.format_exc())
    else:
        render_momentum_help()


def display_results(results: list, errors: list, tab_name: str) -> None:
    """显示选股结果"""
    if errors:
        with st.expander("⚠️ 部分标的获取失败"):
            for err in errors:
                st.text(err)

    if not results:
        st.info("没有找到符合条件的标的，请尝试放宽筛选条件")
        return

    for r in results:
        r["股票名称"] = get_stock_name(r["标的"])

    st.markdown("---")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("筛选结果", len(results))
    bullish = sum(1 for r in results if r.get("技术面信号") == "看多")
    col2.metric("看多信号", bullish)
    neutral = sum(1 for r in results if r.get("技术面信号") == "中性")
    col3.metric("中性信号", neutral)
    bearish = sum(1 for r in results if r.get("技术面信号") == "看空")
    col4.metric("看空信号", bearish)

    st.markdown("---")
    st.subheader("📋 选股结果")

    df = pd.DataFrame(results)

    def style_signal(val):
        if val == "看多":
            return "color: green; font-weight: bold"
        elif val == "看空":
            return "color: red; font-weight: bold"
        return "color: gray"

    def style_change_pct(val):
        if val > 0:
            return "color: green"
        elif val < 0:
            return "color: red"
        return ""

    def style_score(val):
        if val >= 70:
            return "color: green; font-weight: bold"
        elif val >= 50:
            return "color: blue"
        elif val >= 30:
            return "color: orange"
        return "color: red"

    display_df = df.copy()
    cols = ["标的", "股票名称"] + [c for c in display_df.columns if c not in ["标的", "股票名称"]]
    display_df = display_df[cols]

    styled_df = display_df.style.map(
        style_signal, subset=["技术面信号"]
    ).map(
        style_change_pct, subset=["涨跌幅"]
    ).map(
        style_score, subset=["综合评分"]
    ).format(
        {
            "最新价": "{:.3f}",
            "涨跌幅": "{:+.2f}%",
            "MA5": "{:.3f}",
            "MA20": "{:.3f}",
            "MA60": "{:.3f}",
            "RSI": "{:.1f}",
            "MACD柱": "{:.4f}",
            "布林带位置": "{:.2f}",
            "量比": "{:.2f}"
        }
    )

    st.dataframe(styled_df, use_container_width=True)

    st.session_state["last_stock_picker_results"] = results

    st.markdown("---")
    st.subheader("📎 快速操作")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("💾 导出结果 (CSV)", use_container_width=True):
            csv = df.to_csv(index=False, encoding="utf-8-sig")
            st.download_button(
                label="📥 点击下载",
                data=csv,
                file_name="stock_picker_results.csv",
                mime="text/csv"
            )
    with col2:
        if st.button("🔄 刷新结果", use_container_width=True):
            st.rerun()


def render_tech_help() -> None:
    """渲染技术筛选帮助信息"""
    st.markdown("---")
    st.subheader("📖 使用说明")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("""
        1. 在左侧选择股票池或自定义标的
        2. 设置技术面筛选条件
        3. 点击【开始选股】按钮
        4. 查看筛选结果并导出
        """)

    with col2:
        st.markdown("""
        **评分说明**:
        - ≥70分: 强势看多
        - 50-69分: 看多
        - 30-49分: 中性
        - <30分: 看空
        """)

    if "last_stock_picker_results" in st.session_state:
        st.markdown("---")
        st.info("💡 提示: 左侧调整参数后点击【开始选股】更新结果")


def render_momentum_help() -> None:
    """渲染动量选股帮助信息"""
    st.markdown("---")
    st.subheader("📖 动量选股说明")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("""
        **选股逻辑**:
        1. 分析股票的技术面特征
        2. 计算动量评分（0-100分）
        3. 评分 ≥ 60分的股票入选
        4. 预测未来5日上涨概率
        """)

    with col2:
        st.markdown("""
        **评分标准**:
        - 均线多头排列: +20分
        - 20日动量为正: +20分
        - MACD多头/金叉: +25分
        - RSI适中且走强: +20分
        - 量比 > 1.0: +15分
        """)

    st.markdown("---")
    st.info("💡 提示: 降低最小评分阈值可获得更多候选股票")

    if "last_momentum_results" in st.session_state:
        st.markdown("---")
        st.info(f"💡 提示: 上次选股结果共 {len(st.session_state['last_momentum_results'])} 只股票")
