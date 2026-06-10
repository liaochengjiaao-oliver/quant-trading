"""
持仓跟踪与调仓建议
记录当前持仓，对比最新信号，输出具体买卖操作
"""
import json
import pandas as pd
from pathlib import Path
from config import DATA_DIR, INITIAL_CASH

PORTFOLIO_FILE = DATA_DIR / "my_portfolio.json"


def load_portfolio():
    """加载当前持仓"""
    if not PORTFOLIO_FILE.exists():
        return {"cash": INITIAL_CASH, "positions": {}}
    with open(PORTFOLIO_FILE) as f:
        return json.load(f)


def save_portfolio(portfolio):
    """保存持仓"""
    with open(PORTFOLIO_FILE, "w") as f:
        json.dump(portfolio, f, ensure_ascii=False, indent=2)


def show_portfolio():
    """显示当前持仓"""
    portfolio = load_portfolio()
    print("=" * 50)
    print("  当前持仓")
    print("=" * 50)
    print(f"  现金: ¥{portfolio['cash']:,.0f}")

    positions = portfolio.get("positions", {})
    if not positions:
        print("  无股票持仓")
        return

    print(f"\n{'代码':<8}{'股数':<8}{'买入价':<10}")
    print("-" * 30)
    for code, info in positions.items():
        print(f"  {code:<8}{info['shares']:<8}¥{info['cost']:.2f}")
    print("=" * 50)


def generate_rebalance_orders():
    """对比持仓和最新信号，生成调仓指令"""
    signal_path = DATA_DIR / "latest_signal.csv"
    if not signal_path.exists():
        print("错误: 请先运行 signal_generator.py 生成最新信号")
        return

    portfolio = load_portfolio()
    signals = pd.read_csv(signal_path, dtype={"code": str})
    target_codes = set(signals["code"].tolist())
    current_positions = portfolio.get("positions", {})
    current_codes = set(current_positions.keys())

    to_sell = current_codes - target_codes
    to_buy = target_codes - current_codes
    to_hold = current_codes & target_codes

    print("=" * 60)
    print("  调仓建议")
    print("=" * 60)

    if to_sell:
        print(f"\n  【卖出】 {len(to_sell)} 只:")
        for code in sorted(to_sell):
            info = current_positions[code]
            print(f"    {code} - {info['shares']}股 (成本¥{info['cost']:.2f})")

    if to_buy:
        print(f"\n  【买入】 {len(to_buy)} 只:")
        per_stock = portfolio["cash"] / max(len(to_buy), 1)
        for code in sorted(to_buy):
            row = signals[signals["code"] == code]
            if not row.empty:
                price = row["price"].iloc[0]
                name = row["name"].iloc[0]
                shares = int(per_stock / price / 100) * 100
                print(f"    {code} {name} - 约{shares}股 (¥{price:.2f})")

    if to_hold:
        print(f"\n  【继续持有】 {len(to_hold)} 只:")
        for code in sorted(to_hold):
            print(f"    {code}")

    if not to_sell and not to_buy:
        print("\n  无需调仓，持仓与信号一致")

    print("=" * 60)


def init_portfolio(cash=INITIAL_CASH):
    """初始化空仓组合"""
    portfolio = {"cash": cash, "positions": {}}
    save_portfolio(portfolio)
    print(f"已初始化持仓，现金 ¥{cash:,.0f}")


def record_buy(code, shares, price):
    """记录买入"""
    portfolio = load_portfolio()
    cost = shares * price
    if cost > portfolio["cash"]:
        print(f"现金不足: 需要 ¥{cost:,.0f}，可用 ¥{portfolio['cash']:,.0f}")
        return

    portfolio["cash"] -= cost
    positions = portfolio.get("positions", {})
    if code in positions:
        old_shares = positions[code]["shares"]
        old_cost = positions[code]["cost"]
        new_shares = old_shares + shares
        new_cost = (old_shares * old_cost + shares * price) / new_shares
        positions[code] = {"shares": new_shares, "cost": new_cost}
    else:
        positions[code] = {"shares": shares, "cost": price}

    portfolio["positions"] = positions
    save_portfolio(portfolio)
    print(f"买入 {code} {shares}股 @ ¥{price:.2f}，花费 ¥{cost:,.0f}")


def record_sell(code, shares, price):
    """记录卖出"""
    portfolio = load_portfolio()
    positions = portfolio.get("positions", {})
    if code not in positions:
        print(f"未持有 {code}")
        return

    current_shares = positions[code]["shares"]
    if shares > current_shares:
        print(f"持有{current_shares}股，不足卖出{shares}股")
        return

    revenue = shares * price
    portfolio["cash"] += revenue

    if shares == current_shares:
        del positions[code]
    else:
        positions[code]["shares"] -= shares

    portfolio["positions"] = positions
    save_portfolio(portfolio)

    cost_basis = positions.get(code, {}).get("cost", 0) or price
    pnl = (price - cost_basis) * shares
    print(f"卖出 {code} {shares}股 @ ¥{price:.2f}，收入 ¥{revenue:,.0f}，盈亏 ¥{pnl:,.0f}")


def get_rebalance_data():
    """返回调仓数据，供 Web 界面使用"""
    signal_path = DATA_DIR / "latest_signal.csv"
    if not signal_path.exists():
        return None

    portfolio = load_portfolio()
    signals = pd.read_csv(signal_path, dtype={"code": str})
    target_codes = set(signals["code"].tolist())
    current_positions = portfolio.get("positions", {})
    current_codes = set(current_positions.keys())

    to_sell = []
    for code in sorted(current_codes - target_codes):
        info = current_positions[code]
        to_sell.append({"code": code, "shares": info["shares"], "cost": info["cost"]})

    to_buy = []
    available_cash = portfolio["cash"]
    buy_codes = target_codes - current_codes
    per_stock = available_cash / max(len(buy_codes), 1)
    for code in sorted(buy_codes):
        row = signals[signals["code"] == code]
        if not row.empty:
            price = row["price"].iloc[0]
            name = row["name"].iloc[0]
            shares = int(per_stock / price / 100) * 100
            to_buy.append({"code": code, "name": name, "price": price, "shares": shares})

    to_hold = sorted(current_codes & target_codes)

    return {
        "to_sell": to_sell,
        "to_buy": to_buy,
        "to_hold": to_hold,
    }


if __name__ == "__main__":
    import sys
    args = sys.argv[1:]

    if not args or args[0] == "show":
        show_portfolio()
    elif args[0] == "rebalance":
        generate_rebalance_orders()
    elif args[0] == "init":
        cash = float(args[1]) if len(args) > 1 else INITIAL_CASH
        init_portfolio(cash)
    elif args[0] == "buy" and len(args) >= 4:
        record_buy(args[1], int(args[2]), float(args[3]))
    elif args[0] == "sell" and len(args) >= 4:
        record_sell(args[1], int(args[2]), float(args[3]))
    else:
        print("用法:")
        print("  python portfolio_tracker.py show          - 显示持仓")
        print("  python portfolio_tracker.py rebalance     - 生成调仓建议")
        print("  python portfolio_tracker.py init [金额]    - 初始化持仓")
        print("  python portfolio_tracker.py buy 代码 股数 价格")
        print("  python portfolio_tracker.py sell 代码 股数 价格")
