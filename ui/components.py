from __future__ import annotations

from datetime import datetime

import streamlit as st


def render_updated_at(label: str = "页面刷新时间") -> None:
    """Render a consistent timestamp caption for all pages."""
    st.caption(f"{label}: {datetime.now().strftime('%H:%M:%S')}")


def render_alert_card(level: str, message: str, time_text: str) -> None:
    """Render unified alert card style."""
    color = {"🔴 高": "red", "🟡 中": "orange", "🟢 低": "green"}.get(level, "gray")
    st.markdown(
        f"<div style='padding: 10px; border-left: 5px solid {color}; background-color: #f8f9fa; margin: 5px 0;'>"
        f"<strong>{level}</strong> - {message} <span style='float: right; color: gray;'>{time_text}</span>"
        f"</div>",
        unsafe_allow_html=True,
    )


def confirm_action(action_key: str, label: str, help_text: str = "") -> bool:
    """Render a confirm checkbox + button pair for risky actions."""
    checkbox_key = f"{action_key}_confirm"
    checked = st.checkbox(f"确认执行：{label}", key=checkbox_key, help=help_text or None)
    return checked
