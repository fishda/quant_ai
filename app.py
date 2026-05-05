"""Quant AI Web interface entrypoint."""
from __future__ import annotations

import streamlit as st

from pages.ai_decision import render_ai_decision_page
from pages.backtest_lab import render_backtest_page
from pages.dashboard import render_dashboard_page
from pages._data_update_manager import render_data_update_manager_page
from pages.execution import render_execution_page
from pages.market_data import render_market_data_page
from pages.money_management import render_money_management_page
from pages.ops_audit import render_ops_audit_page
from pages.portfolio import render_portfolio_page
from pages.risk_center import render_risk_center_page
from pages.risk_control import render_risk_control_page
from pages.stock_picker import render_stock_picker_page
from pages._stock_pool_manager import render_stock_pool_manager_page
from pages.strategy_market import render_strategy_market_page
from pages.strategy_wizard import render_strategy_wizard_page
from pages.performance_analysis import render_performance_analysis_page
from state.session_state import init_session_state

try:
    from src.websocket_client import get_websocket_client  # noqa: F401

    WEBSOCKET_AVAILABLE = True
except ImportError:
    WEBSOCKET_AVAILABLE = False
    print("[WebUI] WebSocket client not available")

try:
    from src.websocket_server import get_websocket_server

    WEBSOCKET_SERVER_AVAILABLE = True
except ImportError:
    WEBSOCKET_SERVER_AVAILABLE = False
    print("[WebUI] WebSocket server not available")


st.set_page_config(
    page_title="Quant AI Trading System",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _check_dependencies() -> None:
    """Check runtime dependencies required by this Streamlit app."""
    try:
        import finshare as _finshare  # noqa: F401
    except ModuleNotFoundError:
        st.error(
            "❌ 检测到当前运行环境未安装 `finshare`，回测/行情会失败。\n\n"
            "请在**启动 Streamlit 的同一环境**执行以下任一命令安装：\n"
            "- `python -m pip install finshare`\n"
            "- 或（推荐，明确使用项目虚拟环境）`./.venv/Scripts/python -m pip install finshare`\n\n"
            "安装完成后，重启 Streamlit 再试。"
        )
        st.stop()


def _ensure_websocket_server() -> None:
    """Start local websocket server in background if available."""
    if not (WEBSOCKET_AVAILABLE and WEBSOCKET_SERVER_AVAILABLE):
        return

    if st.session_state.get("_ws_server_bootstrapped", False):
        return

    try:
        server = get_websocket_server()
        if not getattr(server, "is_running", False):
            server.start_in_thread()
        st.session_state["_ws_server_bootstrapped"] = True
    except Exception as exc:
        # 非阻断：行情页仍可自动降级到轮询模式
        print(f"[WebUI] Failed to bootstrap websocket server: {exc}")


def _render_header() -> list:
    """Render page title and tab navigation."""
    st.markdown(
        """
<style>
    .main-header {
        font-size: 3rem;
        font-weight: bold;
        color: #1f77b4;
        text-align: center;
        margin-bottom: 2rem;
    }
</style>
""",
        unsafe_allow_html=True,
    )
    st.markdown('<h1 class="main-header">📊 Quant AI Trading System</h1>', unsafe_allow_html=True)
    with st.sidebar:
        st.markdown("### ⚙️ 全局刷新策略")
        refresh_profile = st.selectbox(
            "刷新档位",
            options=["低频", "中频", "高频"],
            index=["低频", "中频", "高频"].index(st.session_state.get("refresh_profile", "中频")),
            help="影响行情/风控/AI/总览页的默认自动刷新间隔。",
        )
        st.session_state["refresh_profile"] = refresh_profile
    return st.tabs(["🏠 总览", "🎯 智能选股", "📚 战法超市", "🧙 向导", "📊 组合优化", "💰 资金管理", "🛡️ 风控引擎", "📊 绩效分析", "📈 行情质量", "🔍 研究回测", "🧠 AI决策", "⚖️ 风控中心", "🤖 执行交易", "🛠️ 系统审计", "📦 股票池管理", "🔄 数据更新"])


def main() -> None:
    """Main entrypoint."""
    _check_dependencies()
    init_session_state()
    _ensure_websocket_server()
    tabs = _render_header()

    with tabs[0]:
        render_dashboard_page()
    with tabs[1]:
        render_stock_picker_page()
    with tabs[2]:
        render_strategy_market_page()
    with tabs[3]:
        render_strategy_wizard_page()
    with tabs[4]:
        render_portfolio_page()
    with tabs[5]:
        render_money_management_page()
    with tabs[6]:
        render_risk_control_page()
    with tabs[7]:
        render_performance_analysis_page()
    with tabs[8]:
        render_market_data_page(websocket_available=WEBSOCKET_AVAILABLE)
    with tabs[9]:
        render_backtest_page()
    with tabs[10]:
        render_ai_decision_page()
    with tabs[11]:
        render_risk_center_page()
    with tabs[12]:
        render_execution_page()
    with tabs[13]:
        render_ops_audit_page()
    with tabs[14]:
        render_stock_pool_manager_page()
    with tabs[15]:
        render_data_update_manager_page()

    st.markdown("---")
    st.markdown(
        "<div style='text-align: center; color: gray;'>📊 Quant AI Trading System v2.0 | Built with Streamlit</div>",
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
