from __future__ import annotations

import streamlit as st
from services.stock_picker_service import (
    get_available_pools,
    get_pool_stocks,
    add_stock_to_pool,
    remove_stock_from_pool,
    update_stock_name,
    create_new_pool,
    delete_pool,
)
from ui.components import render_updated_at


def render_stock_pool_manager_page() -> None:
    """股票池管理页面"""
    st.header("📦 股票池管理")
    render_updated_at()

    tab1, tab2 = st.tabs(["📋 管理股票", "➕ 管理股票池"])

    with tab1:
        render_stock_management()

    with tab2:
        render_pool_management()


def render_stock_management() -> None:
    """管理股票"""
    st.subheader("管理股票")

    pools = get_available_pools()
    selected_pool = st.selectbox("选择股票池", pools, key="pool_select")

    stocks = get_pool_stocks(selected_pool)

    col1, col2, col3 = st.columns([1, 2, 1])
    with col1:
        new_symbol = st.text_input("股票代码", placeholder="如 000001.SZ", key="new_symbol")
    with col2:
        new_name = st.text_input("股票名称", placeholder="如 平安银行", key="new_name")
    with col3:
        st.write("")
        st.write("")
        add_button = st.button("➕ 添加股票", use_container_width=True, key="add_stock")

    if add_button:
        if not new_symbol:
            st.warning("请输入股票代码")
        else:
            success = add_stock_to_pool(selected_pool, new_symbol, new_name)
            if success:
                st.success(f"✅ 成功添加股票: {new_symbol}")
                st.rerun()
            else:
                st.error("❌ 添加失败，股票代码已存在或股票池不存在")

    st.markdown("---")

    if not stocks:
        st.info("该股票池暂无股票")
        return

    df = []
    for i, stock in enumerate(stocks, 1):
        df.append({
            "序号": i,
            "股票代码": stock["symbol"],
            "股票名称": stock["name"],
            "操作": ""
        })

    st.dataframe(df, use_container_width=True, hide_index=True)

    st.markdown("---")
    st.subheader("删除股票")

    stock_symbols = [stock["symbol"] for stock in stocks]
    if stock_symbols:
        delete_symbol = st.selectbox("选择要删除的股票", stock_symbols, key="delete_symbol")
        if st.button("🗑️ 删除选中股票", type="primary", key="delete_stock"):
            success = remove_stock_from_pool(selected_pool, delete_symbol)
            if success:
                st.success(f"✅ 成功删除股票: {delete_symbol}")
                st.rerun()
            else:
                st.error("❌ 删除失败")


def render_pool_management() -> None:
    """管理股票池"""
    st.subheader("管理股票池")

    pools = get_available_pools()

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("### 📋 现有股票池")
        for pool_name in pools:
            stocks = get_pool_stocks(pool_name)
            with st.expander(f"{pool_name} ({len(stocks)}只股票)"):
                if stocks:
                    stock_list = [f"{s['symbol']} - {s['name']}" for s in stocks]
                    st.write("\n".join(stock_list))
                else:
                    st.write("暂无股票")

    with col2:
        st.markdown("### ➕ 创建新股票池")
        new_pool_name = st.text_input("新股票池名称", placeholder="如 我的自选", key="new_pool_name")
        if st.button("创建股票池", use_container_width=True, key="create_pool"):
            if not new_pool_name:
                st.warning("请输入股票池名称")
            else:
                success = create_new_pool(new_pool_name)
                if success:
                    st.success(f"✅ 成功创建股票池: {new_pool_name}")
                    st.rerun()
                else:
                    st.error("❌ 创建失败，股票池名称已存在")

        st.markdown("---")
        st.markdown("### 🗑️ 删除股票池")
        deletable_pools = [p for p in pools if p != "用户自选"]
        if deletable_pools:
            delete_pool_name = st.selectbox("选择要删除的股票池", deletable_pools, key="delete_pool_name")
            if st.button("删除股票池", use_container_width=True, type="primary", key="delete_pool_button"):
                success = delete_pool(delete_pool_name)
                if success:
                    st.success(f"✅ 成功删除股票池: {delete_pool_name}")
                    st.rerun()
                else:
                    st.error("❌ 删除失败")
        else:
            st.info("没有可删除的股票池")


if __name__ == "__main__":
    render_stock_pool_manager_page()