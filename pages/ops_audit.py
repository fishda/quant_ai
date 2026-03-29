from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from services.audit_service import list_audit_events


def render_ops_audit_page() -> None:
    """数据分析与运维审计页面（迁移自原数据分析页，后续扩展审计能力）。"""
    st.header("🛠️ 系统与审计中心")
    st.caption(f"页面刷新时间: {datetime.now().strftime('%H:%M:%S')}")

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
        )

    st.subheader("📁 数据导入")
    uploaded_file = st.file_uploader("上传CSV数据文件", type=["csv"])
    if uploaded_file is not None:
        df = pd.read_csv(uploaded_file)
        st.success(f"✅ 成功加载 {len(df)} 行数据")
        st.dataframe(df.head(10), use_container_width=True)

    st.markdown("---")
    st.subheader("🔧 分析工具")
    analysis_type = st.selectbox(
        "选择分析类型",
        ["相关性分析", "波动率分析", "收益分布", "回撤分析"],
    )

    if analysis_type == "相关性分析":
        st.info("相关性矩阵将显示在这里...")
        corr_data = np.array([[1.0, 0.75, 0.45], [0.75, 1.0, 0.60], [0.45, 0.60, 1.0]])
        corr_df = pd.DataFrame(
            corr_data,
            index=["512690", "510300", "515180"],
            columns=["512690", "510300", "515180"],
        )
        fig = px.imshow(
            corr_df,
            text_auto=True,
            aspect="auto",
            color_continuous_scale="RdBu",
            title="ETF相关性矩阵",
        )
        st.plotly_chart(fig, use_container_width=True)
    elif analysis_type == "收益分布":
        st.info("收益分布直方图将显示在这里...")
        returns = np.random.normal(0.001, 0.02, 1000)
        fig = go.Figure()
        fig.add_trace(go.Histogram(x=returns, nbinsx=50, name="收益分布"))
        fig.add_vline(x=np.mean(returns), line_dash="dash", line_color="red", annotation_text="均值")
        fig.update_layout(title="日收益率分布", xaxis_title="收益率", yaxis_title="频次")
        st.plotly_chart(fig, use_container_width=True)
