import pandas as pd
import yfinance as yf
from flask import Flask, render_template, request, jsonify

# import matplotlib
# import matplotlib.pyplot as plt

# ---------------- 配置参数 ----------------
TICKERS = ['VOO', 'QQQM', 'GLDM', 'VXUS']
PORTFOLIO_WEIGHTS = {'VOO': 0.4, 'QQQM': 0.3, 'GLDM': 0.1, 'VXUS': 0.2}
MONTHLY_AMOUNT = 1000.0

# matplotlib.rcParams['font.sans-serif'] = ['Arial Unicode MS', 'SimHei', 'Microsoft YaHei']
# matplotlib.rcParams['axes.unicode_minus'] = False

# Flask应用初始化
app = Flask(__name__)


def download_data(tickers, start, end):
    """下载股票数据"""
    print(f"Downloading data for {tickers} from {start} to {end}")

    # 确保日期格式正确
    if isinstance(start, pd.Timestamp):
        start = start.strftime('%Y-%m-%d')
    if isinstance(end, pd.Timestamp):
        end = end.strftime('%Y-%m-%d')

    try:
        df = yf.download(tickers, start=start, end=end, progress=False, auto_adjust=True)

        # 处理单个股票和多个股票的情况
        if df.empty:
            raise ValueError(f"No data downloaded for {tickers}")

        # 提取收盘价
        if 'Close' in df.columns or isinstance(df.columns, pd.MultiIndex):
            if isinstance(df.columns, pd.MultiIndex):
                df = df['Close']
            else:
                df = df[['Close']].rename(columns={'Close': tickers[0] if len(tickers) == 1 else tickers})

        if isinstance(df, pd.Series):
            df = df.to_frame()

        df = df.dropna(how='all')

        # 检查每个股票的数据完整性
        for col in df.columns:
            first_valid = df[col].first_valid_index()
            if first_valid and first_valid > df.index[0]:
                print(f"Warning: {col} starts trading from {first_valid}, earlier data will be NaN")

        print(f"Downloaded {len(df)} rows of data, date range: {df.index[0]} to {df.index[-1]}")

        return df
    except Exception as e:
        print(f"Error downloading data: {str(e)}")
        raise


def download_dividends(tickers, start, end):
    """下载股息数据"""
    print(f"Downloading dividend data for {tickers} from {start} to {end}")

    # 确保日期格式正确
    if isinstance(start, pd.Timestamp):
        start = start.strftime('%Y-%m-%d')
    if isinstance(end, pd.Timestamp):
        end = end.strftime('%Y-%m-%d')

    # 如果tickers是单个字符串，转为列表
    if isinstance(tickers, str):
        tickers = [tickers]

    all_dividends = {}

    for ticker in tickers:
        try:
            stock = yf.Ticker(ticker)
            divs = stock.dividends

            # 筛选日期范围内的股息
            if not divs.empty:
                # 移除时区信息以匹配价格数据
                if divs.index.tz is not None:
                    divs.index = divs.index.tz_localize(None)

                divs = divs[(divs.index >= start) & (divs.index <= end)]
                all_dividends[ticker] = divs
                print(f"{ticker}: Found {len(divs)} dividend payments")
                if len(divs) > 0:
                    print(f"  First dividend: {divs.index[0].strftime('%Y-%m-%d')} ${divs.iloc[0]:.4f}")
                    print(f"  Last dividend: {divs.index[-1].strftime('%Y-%m-%d')} ${divs.iloc[-1]:.4f}")
                    print(f"  Total dividends amount: ${divs.sum():.2f}")
            else:
                all_dividends[ticker] = pd.Series(dtype=float)
                print(f"{ticker}: No dividend data")
        except Exception as e:
            print(f"Error downloading dividends for {ticker}: {str(e)}")
            all_dividends[ticker] = pd.Series(dtype=float)

    return all_dividends


def get_investment_days(prices, start_date, end_date, frequency):
    """根据频率生成定投日期"""
    if frequency == 'monthly':
        dates = prices.loc[start_date:end_date].index.to_period('M').unique()
        return pd.DatetimeIndex([prices.index[prices.index.to_period('M') == d][0] for d in dates])
    elif frequency == 'weekly':
        dates = prices.loc[start_date:end_date].index.to_period('W').unique()
        return pd.DatetimeIndex([prices.index[prices.index.to_period('W') == d][0] for d in dates])
    elif frequency == 'bi-weekly':
        dates = prices.loc[start_date:end_date].index.to_period('2W').unique()
        return pd.DatetimeIndex([prices.index[prices.index.to_period('2W') == d][0] for d in dates])
    elif frequency == 'daily':
        return prices.loc[start_date:end_date].index
    else:
        return pd.DatetimeIndex([])


def simulate_dca(prices, weights, monthly_amount, start, end, frequency='monthly', rebalance_frequency='annually',
                 fee_per_trade=0.0, dividends=None):
    """模拟定投策略 - 修正版 (支持股息再投资)"""
    holdings = pd.Series(0.0, index=weights.keys())
    invest_days = get_investment_days(prices, start, end, frequency)
    target_weights = pd.Series(weights)
    history = []
    last_rebalance = None
    total_fees = 0.0
    total_invested_cash = 0.0  # 记录实际投入的现金(含手续费)
    total_dividends_received = 0.0  # 累计收到的股息
    pending_dividend_cash = 0.0  # 待投资的股息现金

    # 根据定投频率调整每次投资金额
    annual_amount = monthly_amount * 12
    periods_per_year = {'monthly': 12, 'weekly': 52, 'bi-weekly': 26, 'daily': 252}.get(frequency, 12)
    invest_amount = annual_amount / periods_per_year

    # 预处理股息数据：将股息日期映射到最近的交易日
    dividend_map = {}
    if dividends is not None:
        print("\n=== 股息日期映射 ===")
        for ticker in weights.keys():
            if ticker in dividends and len(dividends[ticker]) > 0:
                dividend_map[ticker] = {}
                for div_date, div_amount in dividends[ticker].items():
                    # 找到股息日期当天或之后的第一个交易日
                    trading_dates = prices.index[prices.index >= div_date]
                    if len(trading_dates) > 0:
                        mapped_date = trading_dates[0]
                        dividend_map[ticker][mapped_date] = div_amount
                        print(f"{ticker}: 股息日期 {div_date.strftime('%Y-%m-%d')} -> 交易日 {mapped_date.strftime('%Y-%m-%d')} ${div_amount:.4f}")
        print("=" * 50)

    for date in prices.loc[start:end].index:
        price_today = prices.loc[date]

        # 股息收入逻辑 - 使用映射后的日期
        dividend_income = 0.0
        if dividend_map:
            for ticker in weights.keys():
                if ticker in dividend_map and date in dividend_map[ticker]:
                    div_per_share = dividend_map[ticker][date]
                    if holdings[ticker] > 0:
                        dividend_income += holdings[ticker] * div_per_share
                        print(f"{date.strftime('%Y-%m-%d')}: {ticker} 派息 ${div_per_share:.4f}/股, "
                              f"持有 {holdings[ticker]:.2f} 股, 收入 ${holdings[ticker] * div_per_share:.2f}")

        if dividend_income > 0:
            total_dividends_received += dividend_income
            pending_dividend_cash += dividend_income

        # 定投逻辑
        reinvest_dividends = False
        if date in invest_days:
            # 每次定投产生的交易费用 = 标的数量 * 每笔手续费
            num_assets = len([w for w in weights.keys() if weights[w] > 0])
            investment_fees = num_assets * fee_per_trade

            # 可用于购买的金额 = 定投金额 - 手续费
            investable_amount = invest_amount - investment_fees
            total_fees += investment_fees
            total_invested_cash += invest_amount  # 记录总投入(含手续费)

            # 如果有待投资的股息,一起投资
            if pending_dividend_cash > 0:
                # 股息再投资也需要手续费
                dividend_fees = num_assets * fee_per_trade
                total_fees += dividend_fees
                dividend_investable = pending_dividend_cash - dividend_fees

                if dividend_investable > 0:
                    investable_amount += dividend_investable
                    reinvest_dividends = True
                    print(f"{date.strftime('%Y-%m-%d')}: 股息再投资 ${dividend_investable:.2f} "
                          f"(手续费 ${dividend_fees:.2f})")

                pending_dividend_cash = 0.0

            if investable_amount > 0:
                for t in weights.keys():
                    if weights[t] > 0:
                        amt = investable_amount * target_weights[t]
                        holdings[t] += amt / price_today[t]

        # 再平衡逻辑 - 修正版
        rebalance_this_step = False
        if rebalance_frequency != 'none':
            should_rebalance = False
            min_days_since_last = 0

            if rebalance_frequency == 'annually':
                should_rebalance = (date.month == 1 and date.day <= 7)  # 1月第一周
                min_days_since_last = 300
            elif rebalance_frequency == 'quarterly':
                should_rebalance = (date.month in [1, 4, 7, 10] and date.day <= 7)
                min_days_since_last = 80

            if should_rebalance:
                if (last_rebalance is None) or ((date - last_rebalance).days > min_days_since_last):
                    rebalance_this_step = True

        if rebalance_this_step:
            total_value = (holdings * price_today).sum()

            # 再平衡手续费(假设交易所有标的)
            rebalance_fees = len(weights) * fee_per_trade
            total_fees += rebalance_fees
            available_value = total_value - rebalance_fees

            if available_value > 0:
                for t in weights.keys():
                    target_value = available_value * target_weights[t]
                    holdings[t] = target_value / price_today[t]
                last_rebalance = date

        # 记录每日总资产价值
        total_value = (holdings * price_today).sum()
        history.append({
            'date': date,
            'value': total_value,
            'fees': total_fees,
            'invested': total_invested_cash,
            'dividends': total_dividends_received,
            'pending_dividends': pending_dividend_cash
        })

    df = pd.DataFrame(history).set_index('date')
    df['returns'] = df['value'].pct_change().fillna(0)

    # 打印最终统计
    if total_dividends_received > 0:
        print(f"\n=== 股息统计 ===")
        print(f"累计股息收入: ${total_dividends_received:.2f}")
        print(f"最终组合价值: ${df['value'].iloc[-1]:,.2f}")
        print("=" * 50)

    return df


def compute_metrics(df, monthly_amount, frequency='monthly'):
    """计算投资指标 - 修正版 (包含股息信息)"""
    n_years = (df.index[-1] - df.index[0]).days / 365.25
    periods_per_year = {'monthly': 12, 'weekly': 52, 'bi-weekly': 26, 'daily': 252}.get(frequency, 12)

    # 使用实际记录的投入金额
    total_invested = df['invested'].iloc[-1]
    final_value = df['value'].iloc[-1]

    # 股息相关数据
    total_dividends = df['dividends'].iloc[-1] if 'dividends' in df.columns else 0.0

    # 总回报率(考虑手续费)
    total_return = (final_value - total_invested) / total_invested if total_invested > 0 else 0

    # 使用简化的CAGR计算(避免IRR问题)
    cagr = (final_value / total_invested) ** (1 / n_years) - 1 if total_invested > 0 and n_years > 0 else 0

    # 计算最大回撤
    roll_max = df['value'].cummax()
    drawdown = (df['value'] - roll_max) / roll_max
    max_dd = drawdown.min()

    # 安全地获取回撤日期
    try:
        trough = drawdown.idxmin()
        if pd.isna(trough):
            trough = df.index[0]

        peak = df['value'][:trough].idxmax() if not df['value'][:trough].empty else df.index[0]
        if pd.isna(peak):
            peak = df.index[0]

        # 回撤恢复时间
        recovery = df['value'][trough:][df['value'][trough:] >= df['value'][:trough].max()]
        recovery_days = (recovery.index[0] - trough).days if not recovery.empty else None

        # 格式化日期
        dd_peak_date = peak.strftime('%Y-%m-%d') if pd.notna(peak) else 'N/A'
        dd_trough_date = trough.strftime('%Y-%m-%d') if pd.notna(trough) else 'N/A'
    except Exception:
        dd_peak_date = 'N/A'
        dd_trough_date = 'N/A'
        recovery_days = None

    return {
        'total_return': f'{total_return:.2%}',
        'cagr': f'{cagr:.2%}',
        'max_drawdown': f'{max_dd:.2%}',
        'final_value': f'${final_value:,.2f}',
        'total_invested': f'${total_invested:,.2f}',
        'total_fees': f'${df["fees"].iloc[-1]:,.2f}',
        'total_dividends': f'${total_dividends:,.2f}',
        'dd_peak_date': dd_peak_date,
        'dd_trough_date': dd_trough_date,
        'recovery_days': recovery_days,
    }


def simulate_lump_sum(prices, weights, total_amount, start, end, fee_per_trade=0.0, dividends=None):
    """模拟一次性投入策略 (支持股息再投资)"""
    holdings = pd.Series(0.0, index=weights.keys())
    target_weights = pd.Series(weights)
    history = []
    total_fees = 0.0
    total_dividends_received = 0.0

    # 用于记录下次再投资的时间(使用月度频率)
    last_reinvest = None

    # 获取实际的起始日期范围内的数据
    price_range = prices.loc[start:end]
    if price_range.empty:
        return pd.DataFrame()

    # 获取第一个交易日的价格
    first_date = price_range.index[0]
    start_price = price_range.loc[first_date]

    # 计算手续费
    num_assets = len([w for w in weights.keys() if weights[w] > 0])
    investment_fees = num_assets * fee_per_trade
    total_fees += investment_fees

    # 一次性投入
    investable_amount = total_amount - investment_fees
    if investable_amount > 0:
        for t in weights.keys():
            if weights[t] > 0:
                amt = investable_amount * target_weights[t]
                holdings[t] = amt / start_price[t]

    # 用于累积股息,等待下个月再投资
    pending_dividend_cash = 0.0

    # 预处理股息数据：将股息日期映射到最近的交易日
    dividend_map = {}
    if dividends is not None:
        print("\n=== 一次性投入 - 股息日期映射 ===")
        for ticker in weights.keys():
            if ticker in dividends and len(dividends[ticker]) > 0:
                dividend_map[ticker] = {}
                for div_date, div_amount in dividends[ticker].items():
                    # 找到股息日期当天或之后的第一个交易日
                    trading_dates = price_range.index[price_range.index >= div_date]
                    if len(trading_dates) > 0:
                        mapped_date = trading_dates[0]
                        dividend_map[ticker][mapped_date] = div_amount
                        print(f"{ticker}: 股息日期 {div_date.strftime('%Y-%m-%d')} -> 交易日 {mapped_date.strftime('%Y-%m-%d')} ${div_amount:.4f}")
        print("=" * 50)

    # 记录每日总资产价值
    for date in price_range.index:
        price_today = price_range.loc[date]

        # 股息收入逻辑 - 使用映射后的日期
        dividend_income = 0.0
        if dividend_map:
            for ticker in weights.keys():
                if ticker in dividend_map and date in dividend_map[ticker]:
                    div_per_share = dividend_map[ticker][date]
                    if holdings[ticker] > 0:
                        dividend_income += holdings[ticker] * div_per_share
                        print(f"{date.strftime('%Y-%m-%d')}: {ticker} 派息 ${div_per_share:.4f}/股, "
                              f"持有 {holdings[ticker]:.2f} 股, 收入 ${holdings[ticker] * div_per_share:.2f}")

        if dividend_income > 0:
            total_dividends_received += dividend_income
            pending_dividend_cash += dividend_income

        # 股息再投资逻辑 - 每月第一个交易日
        should_reinvest = False
        if pending_dividend_cash > 0:
            # 检查是否是新月份的第一个交易日
            if last_reinvest is None:
                # 首次股息后,等到下个月
                should_reinvest = (date.month != first_date.month or date.year != first_date.year)
            else:
                # 检查是否进入新月份
                should_reinvest = (date.month != last_reinvest.month or date.year != last_reinvest.year)

        if should_reinvest and pending_dividend_cash > 0:
            # 股息再投资需要手续费
            dividend_fees = num_assets * fee_per_trade
            total_fees += dividend_fees
            dividend_investable = pending_dividend_cash - dividend_fees

            if dividend_investable > 0:
                print(f"{date.strftime('%Y-%m-%d')}: 股息再投资 ${dividend_investable:.2f} "
                      f"(手续费 ${dividend_fees:.2f})")

                for t in weights.keys():
                    if weights[t] > 0:
                        amt = dividend_investable * target_weights[t]
                        holdings[t] += amt / price_today[t]

            pending_dividend_cash = 0.0
            last_reinvest = date

        total_value = (holdings * price_today).sum()
        history.append({
            'date': date,
            'value': total_value,
            'fees': total_fees,
            'invested': total_amount,
            'dividends': total_dividends_received,
            'pending_dividends': pending_dividend_cash
        })

    df = pd.DataFrame(history).set_index('date')
    df['returns'] = df['value'].pct_change().fillna(0)

    # 打印最终统计
    if total_dividends_received > 0:
        print(f"\n=== 一次性投入 - 股息统计 ===")
        print(f"累计股息收入: ${total_dividends_received:.2f}")
        print(f"最终组合价值: ${df['value'].iloc[-1]:,.2f}")
        print("=" * 50)

    return df


# ---------------- Flask路由 ----------------
@app.route('/')
def index():
    """主页面"""
    return render_template('index.html')


@app.route('/backtest', methods=['POST'])
def backtest():
    """执行回测"""
    try:
        data = request.json

        # 解析参数
        years = int(data.get('years', 5))
        monthly_amount = float(data.get('monthly_amount', 1000))
        frequency = data.get('frequency', 'monthly')
        rebalance = data.get('rebalance', 'annually')
        fee = float(data.get('fee', 0.35))

        # 解析自定义组合
        portfolio = data.get('portfolio', [])
        custom_weights = {}
        custom_tickers = []

        for item in portfolio:
            ticker = item['ticker'].upper()
            weight = float(item['weight']) / 100.0  # 转换百分比为小数
            if weight > 0:
                custom_tickers.append(ticker)
                custom_weights[ticker] = weight

        # 归一化权重
        total_weight = sum(custom_weights.values())
        if total_weight > 0:
            custom_weights = {k: v/total_weight for k, v in custom_weights.items()}

        # 日期范围
        END_DATE = pd.Timestamp.today().normalize()
        START_DATE = END_DATE - pd.DateOffset(years=years)

        print(f"Backtest period: {START_DATE} to {END_DATE} ({years} years)")

        # 下载数据
        all_tickers = list(set(custom_tickers + ['VOO', 'QQQM']))
        prices = download_data(all_tickers, START_DATE, END_DATE)

        # 验证数据
        if prices.empty:
            raise ValueError("Failed to download price data")

        print(f"Price data shape: {prices.shape}")
        print(f"Available tickers: {prices.columns.tolist()}")

        # 下载股息数据
        print("\nDownloading dividend data...")
        dividends = download_dividends(all_tickers, START_DATE, END_DATE)

        # 找出所有股票中最晚的开始日期(确保所有股票都有数据)
        actual_start_dates = {}
        for ticker in all_tickers:
            if ticker in prices.columns:
                first_valid = prices[ticker].first_valid_index()
                if first_valid:
                    actual_start_dates[ticker] = first_valid

        if actual_start_dates:
            latest_start = max(actual_start_dates.values())
            if latest_start > START_DATE:
                print(f"Adjusting start date from {START_DATE} to {latest_start} due to data availability")
                print(f"Affected tickers: {[k for k, v in actual_start_dates.items() if v == latest_start]}")
                START_DATE = latest_start
                # 重新计算年数和一次性投入金额
                actual_years = (END_DATE - START_DATE).days / 365.25
                lump_sum_amount = monthly_amount * 12 * actual_years
                print(f"Actual backtest period: {actual_years:.1f} years")

        results = {}
        chart_data = {}

        # 计算定投期数并计算一次性投入总额
        periods_per_year = {'monthly': 12, 'weekly': 52, 'bi-weekly': 26, 'daily': 252}.get(frequency, 12)
        if 'lump_sum_amount' not in locals():
            lump_sum_amount = monthly_amount * 12 * years

        # 自定义组合回测
        if custom_tickers:
            # 筛选自定义组合的股息数据
            custom_dividends = {k: v for k, v in dividends.items() if k in custom_tickers}
            combo_df = simulate_dca(prices[custom_tickers], custom_weights, monthly_amount,
                                   START_DATE, END_DATE, frequency=frequency,
                                   rebalance_frequency=rebalance, fee_per_trade=fee,
                                   dividends=custom_dividends)
            combo_metrics = compute_metrics(combo_df, monthly_amount, frequency=frequency)
            results['custom_portfolio'] = combo_metrics
            chart_data['custom_portfolio'] = {
                'dates': combo_df.index.strftime('%Y-%m-%d').tolist(),
                'values': combo_df['value'].tolist()
            }

        # VOO 定投基准
        voo_dividends = {'VOO': dividends.get('VOO', pd.Series(dtype=float))}
        voo_dca_df = simulate_dca(prices[['VOO']], {'VOO': 1.0}, monthly_amount,
                                  START_DATE, END_DATE, frequency=frequency,
                                  rebalance_frequency='none', fee_per_trade=fee,
                                  dividends=voo_dividends)
        voo_dca_metrics = compute_metrics(voo_dca_df, monthly_amount, frequency=frequency)
        results['voo_dca'] = voo_dca_metrics
        chart_data['voo_dca'] = {
            'dates': voo_dca_df.index.strftime('%Y-%m-%d').tolist(),
            'values': voo_dca_df['value'].tolist()
        }

        # QQQM 定投基准
        qqqm_dividends = {'QQQM': dividends.get('QQQM', pd.Series(dtype=float))}
        qqqm_dca_df = simulate_dca(prices[['QQQM']], {'QQQM': 1.0}, monthly_amount,
                                   START_DATE, END_DATE, frequency=frequency,
                                   rebalance_frequency='none', fee_per_trade=fee,
                                   dividends=qqqm_dividends)
        qqqm_dca_metrics = compute_metrics(qqqm_dca_df, monthly_amount, frequency=frequency)
        results['qqqm_dca'] = qqqm_dca_metrics
        chart_data['qqqm_dca'] = {
            'dates': qqqm_dca_df.index.strftime('%Y-%m-%d').tolist(),
            'values': qqqm_dca_df['value'].tolist()
        }

        # VOO 一次性投入基准
        voo_lump_df = simulate_lump_sum(prices[['VOO']], {'VOO': 1.0}, lump_sum_amount,
                                        START_DATE, END_DATE, fee_per_trade=fee,
                                        dividends=voo_dividends)
        voo_lump_metrics = compute_metrics(voo_lump_df, monthly_amount, frequency=frequency)
        results['voo_lump_sum'] = voo_lump_metrics
        chart_data['voo_lump_sum'] = {
            'dates': voo_lump_df.index.strftime('%Y-%m-%d').tolist(),
            'values': voo_lump_df['value'].tolist()
        }

        # QQQM 一次性投入基准
        qqqm_lump_df = simulate_lump_sum(prices[['QQQM']], {'QQQM': 1.0}, lump_sum_amount,
                                         START_DATE, END_DATE, fee_per_trade=fee,
                                         dividends=qqqm_dividends)
        qqqm_lump_metrics = compute_metrics(qqqm_lump_df, monthly_amount, frequency=frequency)
        results['qqqm_lump_sum'] = qqqm_lump_metrics
        chart_data['qqqm_lump_sum'] = {
            'dates': qqqm_lump_df.index.strftime('%Y-%m-%d').tolist(),
            'values': qqqm_lump_df['value'].tolist()
        }

        return jsonify({
            'success': True,
            'results': results,
            'chart_data': chart_data,
            'params': {
                'start_date': START_DATE.strftime('%Y-%m-%d'),
                'end_date': END_DATE.strftime('%Y-%m-%d'),
                'requested_years': years,
                'actual_years': round((END_DATE - START_DATE).days / 365.25, 1),
                'frequency': frequency,
                'rebalance': rebalance,
                'fee': fee,
                'monthly_amount': monthly_amount,
                'lump_sum_amount': lump_sum_amount
            }
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 400


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=35000)
