"""
回测主入口
加载数据 → 构建候选池 → 运行动态小市值轮动回测 → 输出结果
"""
import pandas as pd
import backtrader as bt
from config import (
    DATA_DIR,
    START_DATE,
    END_DATE,
    INITIAL_CASH,
    COMMISSION_RATE,
    SLIPPAGE_RATE,
    HOLD_COUNT,
    UNIVERSE_SIZE,
    MIN_DAILY_AMOUNT,
)
from data_fetcher import (
    get_market_cap_data,
    get_index_daily,
    get_total_shares,
    download_all_klines,
)
from filters import filter_st, filter_pe, filter_market_cap
from strategy import SmallCapRotation
from analyzers import print_report, plot_result


def pre_filter_stocks(market_cap_df):
    """用不依赖 kline 的条件过滤"""
    df = filter_st(market_cap_df)
    df = filter_pe(df)
    df = filter_market_cap(df)
    df = df[~df["code"].str.startswith("92")]
    return df


def liquidity_filter(codes):
    """用 kline 计算日均成交额，返回满足流动性要求的代码"""
    valid_codes = []
    for code in codes:
        kline_path = DATA_DIR / f"kline_{code}.csv"
        if not kline_path.exists():
            continue
        kline = pd.read_csv(kline_path)
        if "amount" not in kline.columns or len(kline) < 20:
            continue
        avg_amount = kline["amount"].tail(60).mean()
        if avg_amount >= MIN_DAILY_AMOUNT:
            valid_codes.append(code)
    return valid_codes


def run_backtest():
    """运行回测"""
    print("=" * 60)
    print("  A股小市值动态轮动策略回测")
    print("=" * 60)

    print("\n[1/5] 获取市值数据并初步过滤...")
    market_cap_df = get_market_cap_data()
    print(f"  全市场目标范围股票: {len(market_cap_df)}")

    pre_filtered = pre_filter_stocks(market_cap_df)
    print(f"  基础过滤后: {len(pre_filtered)}")

    if pre_filtered.empty:
        print("错误: 初步过滤后无可用股票")
        return

    candidates = pre_filtered.nsmallest(UNIVERSE_SIZE, "market_cap")
    candidate_codes = candidates["code"].tolist()

    print(f"\n[2/5] 下载 {len(candidate_codes)} 只候选股票行情...")
    download_all_klines(candidate_codes)

    print("\n[3/5] 流动性过滤...")
    valid_codes = liquidity_filter(candidate_codes)
    print(f"  通过流动性过滤: {len(valid_codes)} 只")

    if len(valid_codes) < HOLD_COUNT:
        print(f"错误: 有效股票数({len(valid_codes)})少于持仓要求({HOLD_COUNT})")
        return

    print("\n[4/5] 获取总股本数据并构建回测引擎...")
    shares_data = get_total_shares()
    shares_available = {c: shares_data[c] for c in valid_codes if c in shares_data}
    print(f"  有总股本数据的股票: {len(shares_available)} 只")

    if len(shares_available) < HOLD_COUNT:
        print("警告: 总股本数据不足，使用市值/最新价估算")
        for code in valid_codes:
            if code not in shares_available:
                row = market_cap_df[market_cap_df["code"] == code]
                if not row.empty:
                    kline_path = DATA_DIR / f"kline_{code}.csv"
                    if kline_path.exists():
                        kline = pd.read_csv(kline_path)
                        if len(kline) > 0 and kline["close"].iloc[-1] > 0:
                            shares_available[code] = (
                                row["market_cap"].iloc[0] / kline["close"].iloc[-1]
                            )

    cerebro = bt.Cerebro()

    index_df = get_index_daily()
    if index_df.empty:
        print("错误: 无法获取沪深300指数数据")
        return

    index_df = index_df.set_index("date")
    index_feed = bt.feeds.PandasData(
        dataname=index_df,
        fromdate=pd.Timestamp(START_DATE),
        todate=pd.Timestamp(END_DATE),
        name="index_000300",
    )
    cerebro.adddata(index_feed)

    loaded_count = 0
    for code in valid_codes:
        if code not in shares_available:
            continue
        kline_path = DATA_DIR / f"kline_{code}.csv"
        if not kline_path.exists():
            continue
        kline = pd.read_csv(kline_path, parse_dates=["date"])
        if len(kline) < 60:
            continue
        kline = kline.set_index("date")
        kline = kline[["open", "high", "low", "close", "volume"]]
        feed = bt.feeds.PandasData(
            dataname=kline,
            fromdate=pd.Timestamp(START_DATE),
            todate=pd.Timestamp(END_DATE),
            name=code,
        )
        cerebro.adddata(feed)
        loaded_count += 1

    print(f"  加载了 {loaded_count} 只股票数据（候选池）")

    if loaded_count < HOLD_COUNT:
        print(f"错误: 有效数据不足({loaded_count} < {HOLD_COUNT})")
        return

    cerebro.addstrategy(SmallCapRotation, shares_data=shares_available)

    cerebro.broker.setcash(INITIAL_CASH)
    cerebro.broker.setcommission(commission=COMMISSION_RATE)
    cerebro.broker.set_slippage_perc(SLIPPAGE_RATE)

    cerebro.addanalyzer(bt.analyzers.SharpeRatio, _name="sharpe")
    cerebro.addanalyzer(bt.analyzers.DrawDown, _name="drawdown")
    cerebro.addanalyzer(bt.analyzers.Returns, _name="returns")
    cerebro.addanalyzer(bt.analyzers.TradeAnalyzer, _name="trades")
    cerebro.addanalyzer(bt.analyzers.TimeReturn, _name="time_return")

    print(f"\n[5/5] 运行回测 ({START_DATE} ~ {END_DATE})...")
    results = cerebro.run()
    strategy_result = results[0]

    final_value = cerebro.broker.getvalue()
    print(f"\n{'=' * 60}")
    print(f"  初始资金: ¥{INITIAL_CASH:,.0f}")
    print(f"  最终资金: ¥{final_value:,.0f}")
    print(f"  总收益率: {(final_value / INITIAL_CASH - 1) * 100:.2f}%")

    print_report(strategy_result)
    plot_result(cerebro)


if __name__ == "__main__":
    run_backtest()
