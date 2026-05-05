from __future__ import annotations

import streamlit as st
import threading
from datetime import datetime

from services.data_update_service import (
    get_data_update_service,
    trigger_manual_update,
    start_auto_update,
    stop_auto_update
)
from ui.components import render_updated_at


def render_data_update_manager_page() -> None:
    """数据更新管理页面"""
    st.header("🔄 数据更新管理")
    render_updated_at()

    service = get_data_update_service()
    status = service.get_status()

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("当前状态")
        
        status_color = {
            "idle": "🟡",
            "running": "🔴",
            "completed": "🟢",
            "error": "🔴"
        }
        
        st.markdown(f"""
        **状态**: {status_color.get(status.status, "⚪")} {status.status}
        
        **最近更新时间**: {status.last_update_time.strftime("%Y-%m-%d %H:%M:%S") if status.last_update_time else "从未更新"}
        
        **上次更新结果**: {status.message}
        
        **定时任务运行中**: {'✅ 是' if service.is_running() else '❌ 否'}
        """)

    with col2:
        st.subheader("更新统计")
        
        st.markdown(f"""
        **成功更新**: {status.updated_count} 只股票
        
        **更新失败**: {status.failed_count} 只股票
        """)

    st.markdown("---")
    
    st.subheader("手动更新")
    
    if status.status == "running":
        st.warning("⚠️ 正在更新中，请稍后...")
    else:
        if st.button("🔄 立即更新所有数据", type="primary"):
            with st.spinner("正在更新数据..."):
                thread = threading.Thread(target=trigger_manual_update)
                thread.start()
                thread.join()
            st.success("✅ 更新完成！")
            st.rerun()

    st.markdown("---")
    
    st.subheader("定时更新设置")
    
    interval_options = [1, 6, 12, 24]
    selected_interval = st.selectbox("更新间隔（小时）", interval_options, index=3)
    
    col3, col4 = st.columns(2)
    
    with col3:
        if not service.is_running():
            if st.button("▶️ 启动定时更新"):
                start_auto_update(selected_interval)
                st.success(f"✅ 定时更新已启动，每 {selected_interval} 小时更新一次")
                st.rerun()
        else:
            st.info("定时更新运行中")
    
    with col4:
        if service.is_running():
            if st.button("⏹️ 停止定时更新"):
                stop_auto_update()
                st.success("✅ 定时更新已停止")
                st.rerun()
        else:
            st.info("定时更新已停止")

    st.markdown("---")
    
    st.subheader("更新历史记录")
    
    if status.update_history:
        history_data = []
        for i, record in enumerate(status.update_history, 1):
            record_time = datetime.fromisoformat(record["time"])
            history_data.append({
                "序号": i,
                "时间": record_time.strftime("%Y-%m-%d %H:%M:%S"),
                "成功": record["updated_count"],
                "失败": record["failed_count"],
                "耗时": f"{record['duration']:.2f}秒"
            })
        
        st.dataframe(history_data, use_container_width=True, hide_index=True)
    else:
        st.info("暂无更新历史")


if __name__ == "__main__":
    render_data_update_manager_page()