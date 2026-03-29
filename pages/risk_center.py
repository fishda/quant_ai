from __future__ import annotations

import pandas as pd
import streamlit as st
from services.risk_service import (
    get_risk_advanced_panels,
    get_risk_alerts,
    get_risk_metric_cards,
    get_risk_rules_current,
    get_risk_snapshot,
    list_risk_rule_versions,
    rollback_risk_rules,
    save_risk_rules,
)
from ui.components import render_alert_card, render_updated_at


def render_risk_center_page() -> None:
    """风险管理页面"""
    st.header("⚖️ 风险管理看板")
    render_updated_at()
    profile = st.session_state.get("refresh_profile", "中频")
    refresh_map = {"低频": 12, "中频": 5, "高频": 3}
    refresh_sec = st.slider(
        "实时刷新间隔(秒)",
        min_value=2,
        max_value=15,
        value=refresh_map.get(profile, 5),
        key="risk_refresh_sec",
        help=f"当前全局档位: {profile}",
    )

    def _render_realtime_risk_panel() -> dict:
        snapshot_local = get_risk_snapshot()
        st.caption(
            f"数据源: {snapshot_local['source']} | 计算时间: {snapshot_local['updated_at']} | 平均延迟: {snapshot_local['latency_ms']}ms"
        )
        if snapshot_local.get("stale", False):
            st.error("实时风险指标不可用，当前页面显示为降级数据。")
        else:
            st.success("风险指标为实时计算结果。")
        st.markdown("##### 当前生效持仓配置")
        positions = snapshot_local.get("positions", {})
        if positions:
            pos_df = pd.DataFrame([{"标的": symbol, "持仓股数": qty} for symbol, qty in positions.items()])
            st.dataframe(pos_df, use_container_width=True, height=140)
        else:
            st.info("未配置默认持仓。")
        st.subheader("📊 实时风险指标")
        risk_cols = st.columns(4)
        metric_cards = get_risk_metric_cards(snapshot=snapshot_local)
        for idx, card in enumerate(metric_cards[:4]):
            with risk_cols[idx]:
                st.metric(label=card["label"], value=card["value"], delta=card["delta"], delta_color="normal")
        return snapshot_local

    if hasattr(st, "fragment"):
        @st.fragment(run_every=f"{refresh_sec}s")
        def _risk_fragment() -> None:
            snapshot_frag = _render_realtime_risk_panel()
            st.session_state["latest_risk_snapshot"] = snapshot_frag

        _risk_fragment()
        snapshot = st.session_state.get("latest_risk_snapshot", get_risk_snapshot())
    else:
        st.caption("当前版本不支持局部自动刷新，使用手动刷新。")
        if st.button("🔄 刷新风险快照", use_container_width=True):
            snapshot = _render_realtime_risk_panel()
        else:
            snapshot = _render_realtime_risk_panel()

    st.markdown("---")
    st.subheader("⚙️ 风险控制设置")
    current_rules = get_risk_rules_current()
    st.caption(f"当前规则版本: {current_rules.get('version_id', 'default')} | 生效时间: {current_rules.get('effective_at', '--')}")
    col1, col2 = st.columns(2)

    with col1:
        st.markdown("##### 仓位限制")
        max_single = st.slider("单个标的最大仓位 (%)", 10, 50, int(current_rules["rules"].get("max_single_position_pct", 0.30) * 100))
        max_sector = st.slider("单个行业最大仓位 (%)", 20, 80, int(current_rules["rules"].get("max_sector_position_pct", 0.50) * 100))
        st.markdown("##### 止损设置")
        max_dd = st.slider("止损线 (%)", 5, 30, int(current_rules["rules"].get("max_drawdown_pct", 0.20) * 100))
        st.slider("移动止损 (%)", 0, 20, 10)

    with col2:
        st.markdown("##### VaR设置")
        st.selectbox("VaR置信度", ["95%", "99%"], index=0)
        var_limit = st.number_input("VaR限额 (%)", value=float(current_rules["rules"].get("var_limit_pct", 0.02) * 100))
        st.markdown("##### 回撤控制")
        effective_at = st.text_input("规则生效时间", value=snapshot["updated_at"], help="格式示例: 2026-03-27 14:30:00")
        reason = st.text_input("变更原因（审计必填）", value="")
        rollback_target = st.selectbox(
            "回滚目标版本",
            options=[""] + [r.get("version_id", "") for r in reversed(list_risk_rule_versions(limit=20))],
            index=0,
        )
        if st.button("💾 保存风控设置"):
            rules = {
                "max_single_position_pct": max_single / 100.0,
                "max_sector_position_pct": max_sector / 100.0,
                "max_drawdown_pct": max_dd / 100.0,
                "var_limit_pct": float(var_limit) / 100.0,
            }
            version_id = save_risk_rules(rules=rules, actor="web_user", effective_at=effective_at, reason=reason)
            st.success(f"✅ 风险控制设置已保存，版本: {version_id}")
        if st.button("↩️ 回滚到所选版本", disabled=not bool(rollback_target)):
            ok, msg = rollback_risk_rules(rollback_target, actor="web_user", reason=reason)
            if ok:
                st.success(msg)
            else:
                st.error(msg)

    st.markdown("---")
    st.subheader("🧮 实时高级风险")
    advanced = get_risk_advanced_panels(snapshot=snapshot)
    adv_col1, adv_col2 = st.columns(2)
    with adv_col1:
        st.markdown("##### 压力测试")
        st.dataframe(pd.DataFrame(advanced["stress_rows"]), use_container_width=True, height=180)
        st.markdown("##### 行业暴露")
        st.dataframe(
            pd.DataFrame(
                [{"行业": k, "暴露占比": f"{v:.2%}"} for k, v in advanced["sector_exposure"].items()]
            ),
            use_container_width=True,
            height=140,
        )
    with adv_col2:
        st.markdown("##### 因子暴露")
        st.dataframe(
            pd.DataFrame(
                [{"因子": k, "暴露": v} for k, v in advanced["factor_exposure"].items()]
            ),
            use_container_width=True,
            height=160,
        )
        st.markdown("##### 相关性突变监控")
        st.metric("相关性偏移", f"{advanced['corr_shift']:.3f}", delta="告警" if advanced["regime_changed"] else "正常")

    st.markdown("---")
    st.subheader("🚨 风险预警")
    for alert in get_risk_alerts(snapshot=snapshot):
        render_alert_card(alert["level"], alert["message"], alert["time"])
