#!/usr/bin/env python3
"""测试股息功能"""

import pandas as pd
from dca import download_data, download_dividends, simulate_dca, simulate_lump_sum, compute_metrics

# 测试参数
TICKER = 'VOO'
START_DATE = pd.Timestamp('2020-01-01')
END_DATE = pd.Timestamp('2024-10-26')
MONTHLY_AMOUNT = 1000.0

print("=" * 60)
print("测试股息功能")
print("=" * 60)

# 下载价格数据
print(f"\n1. 下载 {TICKER} 价格数据...")
prices = download_data([TICKER], START_DATE, END_DATE)
print(f"   价格数据行数: {len(prices)}")

# 下载股息数据
print(f"\n2. 下载 {TICKER} 股息数据...")
dividends = download_dividends([TICKER], START_DATE, END_DATE)
print(f"   股息支付次数: {len(dividends[TICKER])}")
if len(dividends[TICKER]) > 0:
    print(f"   股息日期范围: {dividends[TICKER].index[0]} 到 {dividends[TICKER].index[-1]}")
    print(f"   股息总额示例 (前5次):")
    for date, amount in dividends[TICKER].head().items():
        print(f"     {date.strftime('%Y-%m-%d')}: ${amount:.4f}")

# 测试定投模拟 (带股息)
print(f"\n3. 测试定投模拟 (带股息再投资)...")
dca_df = simulate_dca(
    prices[[TICKER]],
    {TICKER: 1.0},
    MONTHLY_AMOUNT,
    START_DATE,
    END_DATE,
    frequency='monthly',
    rebalance_frequency='none',
    fee_per_trade=0.35,
    dividends=dividends
)

print(f"   模拟数据行数: {len(dca_df)}")
print(f"   最终价值: ${dca_df['value'].iloc[-1]:,.2f}")
print(f"   总投入: ${dca_df['invested'].iloc[-1]:,.2f}")
print(f"   累计股息: ${dca_df['dividends'].iloc[-1]:,.2f}")
print(f"   总手续费: ${dca_df['fees'].iloc[-1]:,.2f}")

# 计算指标
print(f"\n4. 计算投资指标...")
metrics = compute_metrics(dca_df, MONTHLY_AMOUNT, frequency='monthly')
print(f"   总回报率: {metrics['total_return']}")
print(f"   年化收益率 (CAGR): {metrics['cagr']}")
print(f"   最大回撤: {metrics['max_drawdown']}")
print(f"   最终价值: {metrics['final_value']}")
print(f"   总投入: {metrics['total_invested']}")
print(f"   总手续费: {metrics['total_fees']}")
print(f"   累计股息: {metrics['total_dividends']}")

# 测试一次性投入模拟 (带股息)
print(f"\n5. 测试一次性投入 (带股息再投资)...")
lump_sum_amount = MONTHLY_AMOUNT * 12 * ((END_DATE - START_DATE).days / 365.25)
lump_df = simulate_lump_sum(
    prices[[TICKER]],
    {TICKER: 1.0},
    lump_sum_amount,
    START_DATE,
    END_DATE,
    fee_per_trade=0.35,
    dividends=dividends
)

print(f"   一次性投入金额: ${lump_sum_amount:,.2f}")
print(f"   最终价值: ${lump_df['value'].iloc[-1]:,.2f}")
print(f"   累计股息: ${lump_df['dividends'].iloc[-1]:,.2f}")
print(f"   总手续费: ${lump_df['fees'].iloc[-1]:,.2f}")

lump_metrics = compute_metrics(lump_df, MONTHLY_AMOUNT, frequency='monthly')
print(f"   总回报率: {lump_metrics['total_return']}")
print(f"   年化收益率 (CAGR): {lump_metrics['cagr']}")

print("\n" + "=" * 60)
print("测试完成!")
print("=" * 60)
