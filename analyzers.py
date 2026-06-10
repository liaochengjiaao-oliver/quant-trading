"""
回测结果分析与可视化
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import numpy as np

plt.rcParams["font.sans-serif"] = ["Arial Unicode MS", "SimHei", "PingFang SC"]
plt.rcParams["axes.unicode_minus"] = False


def print_report(strategy_result):
    """打印回测报告"""
    print("\n" + "=" * 50)
    print("回测报告")
    print("=" * 50)

    sharpe = strategy_result.analyzers.sharpe.get_analysis()
    drawdown = strategy_result.analyzers.drawdown.get_analysis()
    returns = strategy_result.analyzers.returns.get_analysis()
    trades = strategy_result.analyzers.trades.get_analysis()

    annual_return = returns.get("rnorm100", 0)
    sharpe_ratio = sharpe.get("sharperatio", 0) or 0
    max_drawdown = drawdown.get("max", {}).get("drawdown", 0)
    max_dd_duration = drawdown.get("max", {}).get("len", 0)

    total_trades = trades.get("total", {}).get("total", 0)
    won = trades.get("won", {}).get("total", 0)
    lost = trades.get("lost", {}).get("total", 0)
    win_rate = won / total_trades * 100 if total_trades > 0 else 0

    print(f"  年化收益率:     {annual_return:.2f}%")
    print(f"  夏普比率:       {sharpe_ratio:.3f}")
    print(f"  最大回撤:       {max_drawdown:.2f}%")
    print(f"  最大回撤持续:   {max_dd_duration} 天")
    print(f"  总交易次数:     {total_trades}")
    print(f"  盈利次数:       {won}")
    print(f"  亏损次数:       {lost}")
    print(f"  胜率:           {win_rate:.1f}%")
    print("=" * 50)


def print_yearly_returns(strategy_result, initial_cash):
    """打印年度收益分解"""
    try:
        returns_analyzer = strategy_result.analyzers.returns.get_analysis()
        print("\n年度收益分解:")
        print("-" * 40)
        for key, val in sorted(returns_analyzer.items()):
            if key.startswith("r") and key[1:].isdigit():
                year = key[1:]
                print(f"  {year}年: {val * 100:.2f}%")
    except Exception:
        pass


def plot_result(cerebro):
    """绘制净值曲线+回撤图并保存"""
    try:
        strategy = cerebro.runstrats[0][0]
        time_return = strategy.analyzers.time_return.get_analysis()

        dates = sorted(time_return.keys())
        if not dates:
            print("绘图失败: 无净值数据")
            return

        nav = pd.Series(index=dates, dtype=float)
        nav.iloc[0] = 1.0 + time_return[dates[0]]
        for i in range(1, len(dates)):
            nav.iloc[i] = nav.iloc[i - 1] * (1.0 + time_return[dates[i]])

        total_return = (nav.iloc[-1] - 1) * 100

        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 7), height_ratios=[3, 1])

        ax1.plot(nav.index, nav.values, linewidth=1.5, color="#2196F3",
                 label=f"策略净值 (总收益: {total_return:.1f}%)")
        ax1.axhline(y=1.0, color="gray", linestyle="--", alpha=0.5)
        ax1.set_title("小市值轮动策略 — 净值曲线", fontsize=14)
        ax1.set_ylabel("净值")
        ax1.legend(loc="upper left", fontsize=11)
        ax1.grid(True, alpha=0.3)

        cummax = nav.cummax()
        drawdown = (nav - cummax) / cummax * 100
        ax2.fill_between(drawdown.index, drawdown.values, 0, alpha=0.6, color="#F44336")
        max_dd = drawdown.min()
        ax2.set_title(f"回撤 (最大: {max_dd:.1f}%)", fontsize=12)
        ax2.set_ylabel("回撤 (%)")
        ax2.set_xlabel("日期")
        ax2.grid(True, alpha=0.3)

        plt.tight_layout()
        fig.savefig("backtest_result.png", dpi=120, bbox_inches="tight")
        plt.close(fig)
        print("净值曲线已保存至 backtest_result.png")
    except Exception as err:
        print(f"绘图失败: {err}")


def plot_equity_curve(dates, values, benchmark_values=None, filename="equity_curve.png"):
    """绘制净值曲线对比图"""
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8), height_ratios=[3, 1])

    nav = pd.Series(values, index=dates)
    nav_norm = nav / nav.iloc[0]

    ax1.plot(nav_norm.index, nav_norm.values, label="策略净值", linewidth=1.5)

    if benchmark_values is not None:
        bench = pd.Series(benchmark_values, index=dates)
        bench_norm = bench / bench.iloc[0]
        ax1.plot(bench_norm.index, bench_norm.values,
                label="沪深300", linewidth=1, alpha=0.7)

    ax1.set_title("策略净值曲线")
    ax1.legend()
    ax1.grid(True, alpha=0.3)
    ax1.set_ylabel("净值")

    drawdown = (nav / nav.cummax() - 1) * 100
    ax2.fill_between(drawdown.index, drawdown.values, 0, alpha=0.5, color="red")
    ax2.set_title("回撤")
    ax2.set_ylabel("回撤 (%)")
    ax2.grid(True, alpha=0.3)

    plt.tight_layout()
    fig.savefig(filename, dpi=100, bbox_inches="tight")
    plt.close(fig)
    print(f"净值曲线已保存至 {filename}")
