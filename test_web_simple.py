"""Web界面功能测试脚本"""
from __future__ import annotations

import sys
from pathlib import Path

def test_imports():
    """测试所有导入是否成功"""
    print("[测试] 模块导入...")
    
    tests = [
        ("streamlit", "Streamlit"),
        ("plotly.graph_objects", "Plotly"),
        ("src.realtime_data", "RealtimeDataFeed"),
        ("src.data_fetch", "Data Fetch"),
        ("src.backtest_optimized", "Backtest Optimized"),
        ("src.strategy", "Strategy"),
        ("src.risk_manager", "Risk Manager"),
    ]
    
    all_passed = True
    for module, name in tests:
        try:
            __import__(module)
            print(f"  [OK] {name} 导入成功")
        except ImportError as e:
            print(f"  [FAIL] {name} 导入失败: {e}")
            all_passed = False
    
    return all_passed


def test_realtime_quote():
    """测试实时行情获取"""
    print("\n[测试] 实时行情获取...")
    
    try:
        from src.realtime_data import get_realtime_quote
        
        quote = get_realtime_quote("510300.SS")
        
        if quote:
            print(f"  [OK] 实时行情获取成功:")
            print(f"       标的: {quote.get('symbol', 'N/A')}")
            print(f"       收盘价: {quote.get('close', 0):.3f}")
            print(f"       涨跌幅: {quote.get('change_pct', 0):+.2f}%")
        else:
            print("  [WARN] 实时行情返回空值")
            
    except Exception as e:
        print(f"  [FAIL] 实时行情获取失败: {e}")


def test_backtest_function():
    """测试回测功能"""
    print("\n[测试] 回测功能...")
    
    try:
        import pandas as pd
        import numpy as np
        from src.backtest_optimized import run_backtest_fast, summarize_metrics_fast
        from src.strategy import sma_crossover_signals
        
        dates = pd.date_range('2024-01-01', '2024-12-31', freq='D')
        np.random.seed(42)
        prices = 4.0 + np.cumsum(np.random.randn(len(dates)) * 0.02)
        close = pd.Series(prices, index=dates)
        
        # 生成信号（返回DataFrame）
        signals_df = sma_crossover_signals(close, short_window=10, long_window=40)
        position = signals_df['position']
        
        # 运行回测（传递Series而不是.values）
        result = run_backtest_fast(close, position)
        metrics = summarize_metrics_fast(result)
        
        print(f"  [OK] 回测运行成功:")
        print(f"       总收益: {metrics.get('total_return', 0)*100:.2f}%")
        print(f"       夏普比率: {metrics.get('sharpe_ratio', 0):.2f}")
        
    except Exception as e:
        print(f"  [FAIL] 回测功能测试失败: {e}")


def test_risk_manager():
    """测试风险管理器"""
    print("\n[测试] 风险管理器...")
    
    try:
        from src.risk_manager import PortfolioRiskManager
        import pandas as pd
        import numpy as np
        
        rm = PortfolioRiskManager(initial_capital=100000.0)
        
        # 测试添加持仓和更新价格
        rm.add_position("510300.SS", 1000, "ETF")
        prices = {"510300.SS": 4.5}
        
        # 使用已有的 update_portfolio 方法
        rm.update_portfolio(prices)
        
        # 获取风险指标
        metrics = rm.get_risk_metrics(prices)
        
        print(f"  [OK] 风险管理器运行成功:")
        print(f"       组合价值: {metrics.portfolio_value:,.2f}")
        print(f"       现金: {metrics.cash:,.2f}")
        print(f"       VaR 95%: {metrics.var_95:.2%}")
        
    except Exception as e:
        print(f"  [FAIL] 风险管理器测试失败: {e}")


def test_app_structure():
    """测试app.py结构完整性"""
    print("\n[测试] 应用结构...")
    
    try:
        with open('app.py', 'r', encoding='utf-8') as f:
            content = f.read()
        
        required_functions = [
            'render_header',
            'render_dashboard',
            'render_realtime_quotes',
            'render_backtest',
            'render_risk_management',
            'render_auto_trading',
            'render_data_analysis'
        ]
        
        for func in required_functions:
            if f'def {func}()' in content:
                print(f"  [OK] {func}() 函数存在")
            else:
                print(f"  [WARN] {func}() 函数可能缺失")
        
        tabs = ['首页', '实时行情', '策略回测', '风险管理', '自动交易', '数据分析']
        for tab in tabs:
            if tab in content:
                print(f"  [OK] '{tab}' 标签页存在")
            else:
                print(f"  [WARN] '{tab}' 标签页可能缺失")
                
    except Exception as e:
        print(f"  [FAIL] 应用结构测试失败: {e}")


def main():
    print("="*60)
    print("Quant AI Web界面功能测试")
    print("="*60)
    
    if not test_imports():
        print("\n[STOP] 模块导入测试失败")
        return
    
    test_realtime_quote()
    test_backtest_function()
    test_risk_manager()
    test_app_structure()
    
    print("\n" + "="*60)
    print("测试完成!")
    print("="*60)
    print("\n访问地址: http://localhost:8501")


if __name__ == "__main__":
    main()
