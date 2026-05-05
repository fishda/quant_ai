from __future__ import annotations

import streamlit as st


def render_quick_actions():
    """渲染快捷操作栏"""
    st.markdown("### ⚡ 快捷操作")

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        if st.button("🎯 去选股", use_container_width=True):
            st.switch_page("pages/stock_picker.py")
    with col2:
        if st.button("📚 策略超市", use_container_width=True):
            st.switch_page("pages/strategy_market.py")
    with col3:
        if st.button("🧙 策略向导", use_container_width=True):
            st.switch_page("pages/strategy_wizard.py")
    with col4:
        if st.button("📊 回测分析", use_container_width=True):
            st.switch_page("pages/backtest_lab.py")

    st.markdown("---")


def render_help_center():
    """渲染帮助中心"""
    st.markdown("### 📖 帮助与教程")

    with st.expander("🎓 新手入门指南"):
        st.markdown("""
        **第1步：选择策略**
        - 访问【战法超市】选择适合的策略
        - 或使用【策略向导】获得推荐

        **第2步：配置参数**
        - 调整策略参数
        - 使用智能推荐优化参数

        **第3步：回测验证**
        - 点击回测验证策略
        - 查看绩效分析报告

        **第4步：模拟/实盘**
        - 先在模拟盘测试
        - 稳定后再使用实盘
        """)

    with st.expander("💡 使用技巧"):
        st.markdown("""
        **选股技巧**
        - 先用技术指标筛选
        - 再用综合评分排序
        - 保存常用股票池

        **策略优化**
        - 小样本初测
        - 样本外验证
        - 不要过度优化

        **风险管理**
        - 永远不要满仓
        - 设置合理止损
        - 分散投资
        """)

    with st.expander("🔧 常见问题"):
        st.markdown("""
        **Q: 数据源在哪里配置？**
        A: 在【市场质量】页面配置数据源。

        **Q: 策略效果如何评估？**
        A: 主要看夏普比率和最大回撤。

        **Q: 可以导入自定义数据吗？**
        A: 支持CSV导入，在【研究回测】页面。

        **Q: 实盘如何对接？**
        A: 请联系我们获取券商API文档。
        """)

    st.markdown("---")
