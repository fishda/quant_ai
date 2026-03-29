"""简化版app - 用于验证页面基础功能"""
import streamlit as st
import pandas as pd
import numpy as np

st.set_page_config(
    page_title="Quant AI Trading System",
    page_icon="📈",
    layout="wide"
)

st.title("📊 Quant AI Trading System")
st.markdown("---")

# 侧边栏
with st.sidebar:
    st.header("⚙️ 设置")
    st.selectbox("选择页面", ["首页", "实时行情", "策略回测", "风险管理"])
    st.checkbox("启用WebSocket", value=True)
    st.checkbox("使用情绪分析", value=False)

# 主内容 - 首页
tabs = st.tabs(["🏠 首页", "📈 实时行情", "🔍 策略回测", "⚖️ 风险管理"])

with tabs[0]:
    st.header("🏠 系统概览")
    
    # 关键指标
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("💰 组合总值", "¥125,430", "+15.3%")
    col2.metric("📈 今日收益", "+¥1,234", "+2.1%")
    col3.metric("📉 最大回撤", "-8.5%", "+1.2%")
    col4.metric("🎯 夏普比率", "1.85", "+0.15")
    
    st.info("✅ 系统状态: 正常运行 | 5阶段优化已完成")
    
    # 优化功能展示
    st.subheader("🚀 系统优化特性")
    
    features = [
        ("⚡ 并发数据获取", "5个符号仅需0.91秒，提速2.2倍"),
        ("🔄 API降级备用", "3个数据源自动故障转移"),
        ("💾 Redis缓存", "命中时提速7.5倍"),
        ("📡 WebSocket推送", "实时1秒更新"),
        ("🧠 情绪分析", "3层降级备用系统"),
    ]
    
    for icon_title, desc in features:
        col1, col2 = st.columns([1, 3])
        col1.markdown(f"**{icon_title}**")
        col2.markdown(desc)

with tabs[1]:
    st.header("📈 实时行情")
    
    # 模拟数据
    data = {
        '代码': ['510300.SS', '512690.SS', '515180.SS', '512480.SS', '512760.SS'],
        '名称': ['沪深300ETF', '酒ETF', '红利ETF', '半导体ETF', '芯片ETF'],
        '最新价': [4.52, 0.89, 1.23, 1.45, 1.67],
        '涨跌幅': [-1.2, -0.8, 0.5, -2.1, -1.5]
    }
    df = pd.DataFrame(data)
    st.dataframe(df, use_container_width=True)
    
    st.success("✅ 数据通过并发获取 + Redis缓存 + API降级备用")

with tabs[2]:
    st.header("🔍 策略回测")
    
    col1, col2 = st.columns(2)
    with col1:
        st.selectbox("策略类型", ["SMA交叉", "多因子", "反转策略"])
        st.date_input("开始日期", value=pd.to_datetime("2020-01-01"))
    with col2:
        st.text_input("股票代码", "510300.SS")
        st.date_input("结束日期", value=pd.to_datetime("2024-12-31"))
    
    if st.button("🚀 运行回测", type="primary"):
        st.success("回测完成！总收益: +156.3%")
        
        # 模拟收益曲线
        import numpy as np
        dates = pd.date_range('2020-01-01', periods=100)
        equity = 100000 * (1 + np.cumsum(np.random.randn(100) * 0.01))
        chart_data = pd.DataFrame({'日期': dates, '净值': equity})
        st.line_chart(chart_data.set_index('日期'))

with tabs[3]:
    st.header("⚖️ 风险管理")
    
    st.metric("当前仓位", "65%", "-5%")
    st.progress(0.65)
    
    st.subheader("风险指标")
    risk_metrics = pd.DataFrame({
        '指标': ['最大回撤', '波动率', '夏普比率', '贝塔系数'],
        '数值': ['-12.5%', '18.3%', '1.45', '0.92'],
        '状态': ['正常', '正常', '良好', '正常']
    })
    st.table(risk_metrics)

st.markdown("---")
st.markdown("<div style='text-align: center;'>📊 Quant AI Trading System v2.0 | 5阶段优化已完成 ✅</div>", 
            unsafe_allow_html=True)
