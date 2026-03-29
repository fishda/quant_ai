from __future__ import annotations

from datetime import date, datetime

import streamlit as st


def init_session_state() -> None:
    """Initialize shared Streamlit session state keys."""
    defaults = {
        "monitoring": False,
        "monitoring_symbols": [],
        "use_websocket": False,
        "trading": False,
        "mode": "paper",
        "current_jobs": [],
        "active_backtest_job_id": "",
        "last_refresh_ts": datetime.now().strftime("%H:%M:%S"),
        "refresh_profile": "中频",
        "market_data_mode": "realtime",
        "sim_start_date": date(2024, 1, 1),
        "sim_end_date": date(2024, 12, 31),
        "test_mode": False,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value
