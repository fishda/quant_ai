# Tushare 数据源配置说明

## 已完成配置

✅ **Token 已配置**: `b8adbac1486acdd394edc7fff395f294d32cefabf1a44fd6185193a1`

✅ **集成状态**: 已添加到 `MultiSourceDataAdapter` 数据源优先级列表首位

## 数据源优先级（已配置）

1. **tushare** - 首选（收费数据，质量高）
2. **finshare** - 备用（免费数据）
3. **akshare** - 备用（免费数据）
4. **cache** - 最终缓存

## 自动降级机制

当某个数据源失败时，系统会自动降级到下一个数据源：

```
tushare 失败 → finshare → akshare → cache
```

## 测试结果

```
TUSHARE_AVAILABLE: True
数据源优先级: ['tushare', 'finshare', 'akshare', 'cache']
tushare 状态: available=True
```

## 注意事项

1. **Token 权限**: 不同的 tushare token 有不同的数据权限
2. **交易日**: 收费数据可能在非交易日返回空数据
3. **网络**: 确保网络可以访问 tushare 服务器

## 安装依赖

如果 tushare 未安装，请运行：

```bash
pip install tushare
```

## 测试数据获取

```python
from src.data_adapter import fetch_data_with_fallback

# 获取沪深300ETF数据
df = fetch_data_with_fallback("510300.SS")
print(df.tail())
```

## 扩展功能

未来可以使用 tushare 的更多功能：

- `pro.macro()` - 宏观经济数据
- `pro.fina_indicator()` - 财务指标
- `pro.stock_basic()` - 股票基本信息
- `pro.index_daily()` - 指数日线
- `pro.fut_daily()` - 期权/期货数据
