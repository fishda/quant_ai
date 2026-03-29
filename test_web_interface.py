"""Web界面功能测试脚本"""
from __future__ import annotations

import sys
from pathlib import Path

def test_imports():
    """测试所有导入是否成功"""
    print("🧪 测试模块导入...")
    
    try:
        import streamlit as st
        print("✅ Streamlit 导入成功")
    except ImportError as e:
        print(f"❌ Streamlit 导入失败: {e}")
        return False
    
    try:
        import plotly.graph_objects as go
        import plotly.express as px
        print("✅ Plotly 导入成功")
    except ImportError as e:
        print(f"❌ Plotly 导入失败: {e}")
        return False
    
    try:
        from src.realtime_data import RealtimeDataFeed, get_realtime_quote
        print("✅ RealtimeDataFeed 导入成功")
    except ImportError as e:
        print(f"❌ RealtimeDataFeed 导入失败: {e}")
        return False
    
    try:
        from src.data_fetch import get_price_data
        print("✅ Data Fetch 导入成功")
    except ImportError as e:
        print(f"❌ Data Fetch 导入失败: {e}")
        return False
    
    try:
        from src.backtest_optimized import run_backtest_fast, summarize_metrics_fast
        print("✅ Backtest Optimized 导入成功")
    except ImportError as e:
        print(f"❌ Backtest Optimized 导入失败: {e}")
        return False
    
    try:
        from src.strategy import sma_crossover_signals
        print("✅ Strategy 导入成功")
    except ImportError as e:
        print(f"❌ Strategy 导入失败: {e}")
        return False
    
    try:
        from src.risk_manager import PortfolioRiskManager
        print("✅ Risk Manager 导入成功")
    except ImportError as e:
        print(f"❌ Risk Manager 导入失败: {e}")
        return False
    
    return True


def test_realtime_quote():
    """测试实时行情获取"""
    print("\n📊 测试实时行情获取...")
    
    try:
        from src.realtime_data import get_realtime_quote
        
        # 测试获取510300.SS的实时行情
        quote = get_realtime_quote("510300.SS")
        
        if quote:
            print(f"✅ 实时行情获取成功:")
            print(f"   标的: {quote.get('symbol', 'N/A')}")
            print(f"   收盘价: ¥{quote.get('close', 0):.3f}")
            print(f"   涨跌幅: {quote.get('change_pct', 0):+.2f}%")
            print(f"   成交量: {quote.get('volume', 0)/1e6:.1f}M")
        else:
            print("⚠️ 实时行情返回空值（可能是网络问题）")
            
    except Exception as e:
        print(f"❌ 实时行情获取失败: {e}")


def test_backtest_function():
    """测试回测功能"""
    print("\n🔍 测试回测功能...")
    
    try:
        import pandas as pd
        import numpy as np
        from src.backtest_optimized import run_backtest_fast, summarize_metrics_fast
        from src.strategy import sma_crossover_signals
        
        # 创建测试数据
        dates = pd.date_range('2024-01-01', '2024-12-31', freq='D')
        np.random.seed(42)
        prices = 4.0 + np.cumsum(np.random.randn(len(dates)) * 0.02)
        close = pd.Series(prices, index=dates)
        
        # 生成信号
        position = sma_crossover_signals(close, short_window=10, long_window=40)
        
        # 运行回测
        result = run_backtest_fast(close.values, position.values)
        metrics = summarize_metrics_fast(result)
        
        print(f"✅ 回测运行成功:")
        print(f"   总收益: {metrics.get('total_return', 0)*100:.2f}%")
        print(f"   夏普比率: {metrics.get('sharpe_ratio', 0):.2f}")
        print(f"   最大回撤: {metrics.get('max_drawdown', 0)*100:.2f}%")
        
    except Exception as e:
        print(f"❌ 回测功能测试失败: {e}")


def test_risk_manager():
    """测试风险管理器"""
    print("\n⚖️ 测试风险管理器...")
    
    try:
        from src.risk_manager import PortfolioRiskManager
        import pandas as pd
        import numpy as np
        
        # 创建测试数据
        rm = PortfolioRiskManager(initial_capital=100000.0)
        
        dates = pd.date_range('2024-01-01', '2024-12-31', freq='D')
        np.random.seed(42)
        returns = np.random.randn(len(dates)) * 0.01
        
        portfolio_value = rm.update_portfolio_value(dates, returns)
        risk_metrics = rm.calculate_var_cvar(returns)
        
        print(f"✅ 风险管理器运行成功:")
        print(f"   组合价值: ¥{portfolio_value[-1]:,.2f}")
        print(f"   VaR (95%): {risk_metrics.get('var_95', 0)*100:.2f}%")
        print(f"   CVaR (95%): {risk_metrics.get('cvar_95', 0)*100:.2f}%")
        
    except Exception as e:
        print(f"❌ 风险管理器测试失败: {e}")


def test_app_structure():
    """测试app.py结构完整性"""
    print("\n🏗️ 测试应用结构...")
    
    try:
        with open('app.py', 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 检查关键函数
        required_functions = [
            'render_header',
            'render_dashboard',
            'render_realtime_quotes',
            'render_backtest',
            'render_risk_management',
            'render_auto_trading',
            'render_data_analysis'
        ]
        
        missing = []
        for func in required_functions:
            if f'def {func}()' not in content:
                missing.append(func)
        
        if missing:
            print(f"⚠️ 缺少以下函数: {', '.join(missing)}")
        else:
            print("✅ 所有必要函数都已定义")
        
        # 检查标签页
        tabs = ['首页', '实时行情', '策略回测', '风险管理', '自动交易', '数据分析']
        for tab in tabs:
            if tab in content:
                print(f"   ✅ '{tab}' 标签页存在")
            else:
                print(f"   ⚠️ '{tab}' 标签页可能缺失")
                
    except Exception as e:
        print(f"❌ 应用结构测试失败: {e}")


def main():
    """主测试函数"""
    print("="*60)
    print("🚀 Quant AI Web界面功能测试")
    print("="*60)
    
    # 测试1: 模块导入
    if not test_imports():
        print("\n❌ 模块导入测试失败，停止后续测试")
        return
    
    # 测试2: 实时行情
    test_realtime_quote()
    
    # 测试3: 回测功能
    test_backtest_function()
    
    # 测试4: 风险管理
    test_risk_manager()
    
    # 测试5: 应用结构
    test_app_structure()
    
    print("\n" + "="*60)
    print("✅ 测试完成！")
    print("="*60)
    print("\n📋 访问地址: http://localhost:8501")
    print("🌐 按 Ctrl+C 停止服务器")


if __name__ == "__main__":
    main()
