"""
风险监控模块
跟踪实盘持仓的关键风险指标，提供预警
"""
import json
import pandas as pd
import akshare as ak
from datetime import datetime
from config import DATA_DIR, MA_SHORT, MA_LONG, BEAR_POSITION_RATIO

PORTFOLIO_FILE = DATA_DIR / "my_portfolio.json"
MAX_SINGLE_DRAWDOWN = -0.15
MAX_PORTFOLIO_DRAWDOWN = -0.20
MAX_CONCENTRATION = 0.10


def load_portfolio():
    if not PORTFOLIO_FILE.exists():
        return {"cash": 0, "positions": {}}
    with open(PORTFOLIO_FILE) as f:
        return json.load(f)


def get_current_prices(codes):
    """批量获取最新收盘价"""
    prices = {}
    try:
        df = ak.stock_zh_a_spot_em()
        df["代码"] = df["代码"].astype(str).str.zfill(6)
        for code in codes:
            row = df[df["代码"] == code]
            if not row.empty:
                prices[code] = float(row["最新价"].iloc[0])
    except Exception as err:
        print(f"获取实时价格失败: {err}")
    return prices


def check_market_state():
    """检查大盘状态"""
    try:
        df = ak.stock_zh_index_daily(symbol="sh000300")
        if "date" not in df.columns and df.index.name == "date":
            df = df.reset_index()
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").tail(MA_LONG + 5)

        ma_short = df["close"].tail(MA_SHORT).mean()
        ma_long = df["close"].tail(MA_LONG).mean()
        latest_close = df["close"].iloc[-1]

        is_bear = ma_short < ma_long
        state = "熊市" if is_bear else "牛市"
        distance = (ma_short / ma_long - 1) * 100

        return {
            "state": state,
            "index_close": latest_close,
            "ma_short": ma_short,
            "ma_long": ma_long,
            "ma_distance_pct": distance,
            "position_ratio": BEAR_POSITION_RATIO if is_bear else 1.0,
        }
    except Exception as err:
        return {"state": "未知", "error": str(err)}


def run_risk_check():
    """执行完整风险检查"""
    print("=" * 60)
    print(f"  风险监控报告")
    print(f"  时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 60)

    market = check_market_state()
    print(f"\n【大盘状态】")
    print(f"  状态: {market['state']}")
    if "index_close" in market:
        print(f"  沪深300: {market['index_close']:.2f}")
        print(f"  MA{MA_SHORT}: {market['ma_short']:.2f}")
        print(f"  MA{MA_LONG}: {market['ma_long']:.2f}")
        print(f"  均线偏离: {market['ma_distance_pct']:+.2f}%")
        print(f"  建议仓位: {market['position_ratio'] * 100:.0f}%")

    portfolio = load_portfolio()
    positions = portfolio.get("positions", {})

    if not positions:
        print("\n【持仓】无股票持仓")
        print("=" * 60)
        return

    codes = list(positions.keys())
    prices = get_current_prices(codes)

    print(f"\n【持仓风险分析】")
    print(f"  持股数: {len(positions)}")

    total_value = portfolio["cash"]
    position_values = {}
    warnings = []

    for code, info in positions.items():
        current_price = prices.get(code, info["cost"])
        value = current_price * info["shares"]
        position_values[code] = value
        total_value += value

        pnl_pct = (current_price / info["cost"] - 1) if info["cost"] > 0 else 0

        if pnl_pct <= MAX_SINGLE_DRAWDOWN:
            warnings.append(f"  ⚠ {code} 亏损 {pnl_pct*100:.1f}%（触及 {MAX_SINGLE_DRAWDOWN*100:.0f}% 警戒线）")

    stock_value = total_value - portfolio["cash"]
    actual_position_ratio = stock_value / total_value if total_value > 0 else 0

    print(f"  总资产: ¥{total_value:,.0f}")
    print(f"  股票市值: ¥{stock_value:,.0f}")
    print(f"  现金: ¥{portfolio['cash']:,.0f}")
    print(f"  实际仓位: {actual_position_ratio * 100:.1f}%")

    if position_values:
        max_weight = max(position_values.values()) / total_value
        max_code = max(position_values, key=position_values.get)
        print(f"  最大单股占比: {max_code} ({max_weight * 100:.1f}%)")
        if max_weight > MAX_CONCENTRATION:
            warnings.append(f"  ⚠ {max_code} 占比 {max_weight*100:.1f}% 超过 {MAX_CONCENTRATION*100:.0f}% 上限")

    print(f"\n{'代码':<8}{'现价':<8}{'成本':<8}{'盈亏%':<8}{'市值':<10}{'占比':<6}")
    print("-" * 50)
    for code, info in sorted(positions.items()):
        current_price = prices.get(code, info["cost"])
        pnl_pct = (current_price / info["cost"] - 1) * 100 if info["cost"] > 0 else 0
        value = position_values.get(code, 0)
        weight = value / total_value * 100 if total_value > 0 else 0
        print(f"  {code:<8}¥{current_price:<7.2f}¥{info['cost']:<7.2f}"
              f"{pnl_pct:>+6.1f}%  ¥{value:>8,.0f}  {weight:.1f}%")

    if warnings:
        print(f"\n【风险预警】")
        for warn in warnings:
            print(warn)
    else:
        print(f"\n【状态正常】无风险预警")

    print("=" * 60)


def get_risk_data():
    """返回风险数据，供 Web 界面使用"""
    market = check_market_state()
    portfolio = load_portfolio()
    positions = portfolio.get("positions", {})

    if not positions:
        return {
            "market": market,
            "total_value": portfolio["cash"],
            "cash": portfolio["cash"],
            "stock_value": 0,
            "position_ratio": 0,
            "holdings": [],
            "warnings": [],
        }

    codes = list(positions.keys())
    prices = get_current_prices(codes)

    total_value = portfolio["cash"]
    holdings = []
    warnings = []

    for code, info in positions.items():
        current_price = prices.get(code, info["cost"])
        value = current_price * info["shares"]
        total_value += value
        pnl_pct = (current_price / info["cost"] - 1) if info["cost"] > 0 else 0
        holdings.append({
            "code": code,
            "price": current_price,
            "cost": info["cost"],
            "shares": info["shares"],
            "value": value,
            "pnl_pct": pnl_pct,
        })
        if pnl_pct <= MAX_SINGLE_DRAWDOWN:
            warnings.append(f"{code} 亏损 {pnl_pct*100:.1f}%")

    stock_value = total_value - portfolio["cash"]
    position_ratio = stock_value / total_value if total_value > 0 else 0

    for h in holdings:
        h["weight"] = h["value"] / total_value if total_value > 0 else 0

    max_weight = max((h["weight"] for h in holdings), default=0)
    if max_weight > MAX_CONCENTRATION:
        top = max(holdings, key=lambda h: h["weight"])
        warnings.append(f"{top['code']} 占比 {max_weight*100:.1f}% 超限")

    return {
        "market": market,
        "total_value": total_value,
        "cash": portfolio["cash"],
        "stock_value": stock_value,
        "position_ratio": position_ratio,
        "holdings": sorted(holdings, key=lambda h: h["code"]),
        "warnings": warnings,
    }


if __name__ == "__main__":
    run_risk_check()
