from __future__ import annotations

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Any
import streamlit as st
from src.strategy import get_all_strategies
from src.strategy.base import BaseStrategy, StrategyParameter
from src.data_fetch import get_price_data
from services.stock_picker_service import get_stock_name
from ui.components import render_updated_at


STRATEGY_TEMPLATES = {
    "保守型": {
        "description": "低风险稳健策略，适合保守投资者",
        "strategies": ["RSI 策略", "布林带策略"],
        "parameters": {
            "RSI 策略": {"rsi_oversold": 25, "rsi_overbought": 75},
            "布林带策略": {"bb_std": 2.5}
        }
    },
    "稳健型": {
        "description": "中等风险，追求稳定收益",
        "strategies": ["EMA 双均线", "MACD 策略"],
        "parameters": {
            "EMA 双均线": {"ema_short": 15, "ema_long": 50},
            "MACD 策略": {"macd_fast": 12, "macd_slow": 26, "macd_signal": 9}
        }
    },
    "进取型": {
        "description": "高风险高收益，适合激进投资者",
        "strategies": ["海龟交易", "动量策略", "ATR通道突破"],
        "parameters": {
            "海龟交易": {"entry_period": 20, "exit_period": 10},
            "动量策略": {"lookback": 10, "threshold": 0.03},
            "ATR通道突破": {"atr_multiplier": 1.5}
        }
    },
    "震荡型": {
        "description": "适合震荡市场，低买高卖",
        "strategies": ["网格交易", "均值回归", "配对交易"],
        "parameters": {
            "网格交易": {"grid_count": 10, "grid_range": 0.15},
            "均值回归": {"z_score_threshold": 1.0}
        }
    }
}


def _optimize_parameters_for_symbol(
    strategy: BaseStrategy,
    symbol: str,
    base_params: dict[str, Any],
    start_date: str,
    end_date: str
) -> dict[str, Any]:
    """基于历史数据优化参数"""
    df = get_price_data(
        symbol=symbol,
        start=start_date,
        end=end_date,
        source="auto",
        use_cache=True
    )

    if df.empty or len(df) < 100:
        return base_params

    best_params = base_params.copy()
    best_sharpe = -999

    for param in strategy.parameters:
        if param.type == "int" and param.min_value and param.max_value:
            range_size = min(5, (int(param.max_value) - int(param.min_value)) // 2)
            if range_size > 0:
                step = max(1, range_size)
                test_values = range(int(param.default) - range_size, int(param.default) + range_size + 1, step)
                test_values = [v for v in test_values if int(param.min_value) <= v <= int(param.max_value)]

                for test_val in test_values:
                    test_params = best_params.copy()
                    test_params[param.name] = test_val

                    try:
                        result = strategy.generate_signals(df, test_params)
                        sharpe = result.metrics.get("sharpe_ratio", -999)

                        if sharpe > best_sharpe:
                            best_sharpe = sharpe
                            best_params[param.name] = test_val
                    except Exception:
                        continue

    return best_params


def render_strategy_wizard_page() -> None:
    """向导式策略配置页面"""
    st.header("🧙 向导式策略配置")
    render_updated_at()

    st.markdown("---")
    st.markdown("### 📋 配置步骤")

    col1, col2, col3, col4 = st.columns(4)
    step_icons = ["1️⃣", "2️⃣", "3️⃣", "4️⃣"]

    with col1:
        st.markdown(f"{step_icons[0]} **选择风格**")
    with col2:
        st.markdown(f"{step_icons[1]} **选择策略**")
    with col3:
        st.markdown(f"{step_icons[2]} **优化参数**")
    with col4:
        st.markdown(f"{step_icons[3]} **回测验证**")

    st.markdown("---")

    strategies = get_all_strategies()
    strategy_map = {s.name: s for s in strategies}

    if "wizard_state" not in st.session_state:
        st.session_state["wizard_state"] = {
            "step": 1,
            "investor_type": None,
            "selected_strategy": None,
            "parameters": {},
            "optimized": False
        }

    state = st.session_state["wizard_state"]

    if state["step"] == 1:
        st.subheader("步骤1: 选择您的投资风格")

        investor_types = list(STRATEGY_TEMPLATES.keys())
        cols = st.columns(len(investor_types))

        for idx, inv_type in enumerate(investor_types):
            with cols[idx]:
                template = STRATEGY_TEMPLATES[inv_type]
                st.markdown(f"#### {inv_type}")
                st.caption(template["description"])
                st.caption(f"策略数: {len(template['strategies'])}")

                if st.button(f"选择", key=f"btn_{inv_type}", use_container_width=True):
                    state["investor_type"] = inv_type
                    state["step"] = 2
                    st.rerun()

    elif state["step"] == 2:
        st.subheader("步骤2: 选择具体策略")

        if st.button("← 返回上一步"):
            state["step"] = 1
            st.rerun()

        inv_type = state["investor_type"]
        template = STRATEGY_TEMPLATES[inv_type]

        st.markdown(f"**您的风格: {inv_type}**")
        st.markdown(f"推荐策略: {', '.join(template['strategies'])}")

        st.markdown("#### 请选择策略:")

        for strat_name in template["strategies"]:
            if strat_name in strategy_map:
                strat = strategy_map[strat_name]

                with st.container():
                    col_a, col_b = st.columns([3, 1])

                    with col_a:
                        st.markdown(f"**{strat.name}**")
                        st.caption(f"{strat.category} | {strat.description}")

                    with col_b:
                        if st.button(f"选用", key=f"select_{strat_name}", use_container_width=True):
                            state["selected_strategy"] = strat_name
                            state["parameters"] = strat.get_default_params()

                            if strat_name in template["parameters"]:
                                state["parameters"].update(template["parameters"][strat_name])

                            state["step"] = 3
                            st.rerun()

                    st.markdown("---")

    elif state["step"] == 3:
        st.subheader("步骤3: 参数配置与优化")

        if st.button("← 返回上一步"):
            state["step"] = 2
            st.rerun()

        strat_name = state["selected_strategy"]
        strat = strategy_map[strat_name]

        st.markdown(f"**当前策略: {strat.name}**")

        st.markdown("#### 📊 当前参数")
        cols = st.columns(2)

        new_params = {}
        for idx, param in enumerate(strat.parameters):
            with cols[idx % 2]:
                if param.type == "int":
                    new_params[param.name] = st.slider(
                        param.description,
                        min_value=int(param.min_value) if param.min_value else 1,
                        max_value=int(param.max_value) if param.max_value else 100,
                        value=int(state["parameters"].get(param.name, param.default)),
                        key=f"slider_{param.name}"
                    )
                elif param.type == "float":
                    new_params[param.name] = st.number_input(
                        param.description,
                        min_value=float(param.min_value) if param.min_value else 0.0,
                        max_value=float(param.max_value) if param.max_value else 1000.0,
                        value=float(state["parameters"].get(param.name, param.default)),
                        step=0.1,
                        key=f"input_{param.name}"
                    )
                elif param.type == "bool":
                    new_params[param.name] = st.checkbox(
                        param.description,
                        value=state["parameters"].get(param.name, param.default),
                        key=f"checkbox_{param.name}"
                    )

        state["parameters"] = new_params

        st.markdown("---")

        col1, col2 = st.columns(2)

        with col1:
            if st.button("🎯 智能优化参数", use_container_width=True):
                with st.spinner("正在优化参数..."):
                    try:
                        end_date = datetime.now()
                        start_date = end_date - timedelta(days=365)

                        optimized = _optimize_parameters_for_symbol(
                            strategy=strat,
                            symbol="512690.SS",
                            base_params=new_params,
                            start_date=start_date.strftime("%Y-%m-%d"),
                            end_date=end_date.strftime("%Y-%m-%d")
                        )

                        state["parameters"] = optimized
                        state["optimized"] = True
                        st.success("参数优化完成！")
                        st.rerun()

                    except Exception as e:
                        st.warning(f"优化失败: {str(e)}，使用当前参数继续")

        with col2:
            if st.button("➡️ 下一步，回测验证", use_container_width=True):
                state["step"] = 4
                st.rerun()

    elif state["step"] == 4:
        st.subheader("步骤4: 回测验证")

        if st.button("← 返回上一步"):
            state["step"] = 3
            st.rerun()

        strat_name = state["selected_strategy"]
        strat = strategy_map[strat_name]
        params = state["parameters"]

        st.markdown(f"**策略: {strat.name}**")
        st.markdown(f"**参数: {params}**")

        symbol_options = [
            ("512690.SS - 国泰中证证券公司ETF", "512690.SS"),
            ("510300.SS - 华泰柏瑞沪深300ETF", "510300.SS"),
            ("515180.SS - 易方达中证红利ETF", "515180.SS"),
            ("159915.SZ - 易方达创业板ETF", "159915.SZ"),
        ]
        symbol_display = [s[0] for s in symbol_options]
        symbol_map = {s[0]: s[1] for s in symbol_options}

        col1, col2, col3 = st.columns(3)
        with col1:
            selected_display = st.selectbox("测试标的", symbol_display, index=0)
            symbol = symbol_map[selected_display]
        with col2:
            start_date = st.date_input("开始日期", value=datetime(2023, 1, 1), key="wizard_start_date")
        with col3:
            end_date = st.date_input("结束日期", value=datetime.now(), key="wizard_end_date")

        if st.button("🚀 开始回测", type="primary", use_container_width=True):
            with st.spinner("正在回测..."):
                try:
                    df = get_price_data(
                        symbol=symbol,
                        start=start_date.strftime("%Y-%m-%d"),
                        end=end_date.strftime("%Y-%m-%d"),
                        source="auto",
                        use_cache=True
                    )

                    if df.empty:
                        st.error("获取数据失败，请检查网络连接")
                        return

                    result = strat.generate_signals(df, params)
                    metrics = result.metrics

                    st.markdown("---")
                    st.subheader("📊 回测结果")

                    col_m1, col_m2, col_m3, col_m4 = st.columns(4)
                    with col_m1:
                        st.metric("总收益率", f"{metrics['total_return']:.2%}")
                    with col_m2:
                        st.metric("夏普比率", f"{metrics['sharpe_ratio']:.2f}")
                    with col_m3:
                        st.metric("最大回撤", f"{metrics['max_drawdown']:.2%}")
                    with col_m4:
                        st.metric("交易次数", metrics["total_trades"])

                    if metrics['total_return'] > 0 and metrics['max_drawdown'] < 0.5:
                        st.success("✅ 策略表现良好，可考虑使用！")
                    elif metrics['total_return'] > 0:
                        st.info("ℹ️ 策略有正收益，但回撤较大，请注意风险")
                    else:
                        st.warning("⚠️ 策略表现不佳，建议调整参数或换用其他策略")

                    st.markdown("---")

                    col_c1, col_c2 = st.columns(2)
                    with col_c1:
                        if st.button("🔄 重新调整参数"):
                            state["step"] = 3
                            st.rerun()

                    with col_c2:
                        if st.button("✅ 配置完成"):
                            st.success("策略配置完成！可前往战法超市进行详细回测或前往执行交易进行模拟/实盘交易")
                            state["step"] = 1
                            state["investor_type"] = None
                            state["selected_strategy"] = None
                            state["parameters"] = {}
                            state["optimized"] = False

                except Exception as e:
                    st.error(f"回测失败: {str(e)}")

    st.markdown("---")
    st.caption("💡 提示: 向导会根据您的投资风格推荐策略，并可智能优化参数")
