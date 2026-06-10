"""
量化交易系统 — 主入口
提供统一的命令行接口
"""
import sys


def print_usage():
    print("""
╔══════════════════════════════════════════════════╗
║       A股小市值多因子轮动 量化交易系统          ║
╠══════════════════════════════════════════════════╣
║                                                  ║
║  命令:                                           ║
║    python main.py backtest    运行回测            ║
║    python main.py signal      生成今日选股信号    ║
║    python main.py portfolio   查看持仓            ║
║    python main.py rebalance   生成调仓建议        ║
║    python main.py risk        风险监控            ║
║    python main.py refresh     刷新数据            ║
║                                                  ║
║  工作流 (每周一开盘前):                          ║
║    1. python main.py refresh   更新数据           ║
║    2. python main.py risk      检查风险状态       ║
║    3. python main.py signal    获取选股信号       ║
║    4. python main.py rebalance 查看调仓操作       ║
║    5. 手动下单执行                               ║
║                                                  ║
╚══════════════════════════════════════════════════╝
""")


def main():
    if len(sys.argv) < 2:
        print_usage()
        return

    command = sys.argv[1]

    if command == "backtest":
        from backtest import run_backtest
        run_backtest()

    elif command == "signal":
        from signal_generator import generate_signals
        generate_signals()

    elif command == "portfolio":
        from portfolio_tracker import show_portfolio
        show_portfolio()

    elif command == "rebalance":
        from portfolio_tracker import generate_rebalance_orders
        generate_rebalance_orders()

    elif command == "risk":
        from risk_monitor import run_risk_check
        run_risk_check()

    elif command == "refresh":
        from refresh_data import refresh_market_cap, refresh_index, refresh_all_klines
        refresh_market_cap()
        refresh_index()
        refresh_all_klines()

    else:
        print(f"未知命令: {command}")
        print_usage()


if __name__ == "__main__":
    main()
