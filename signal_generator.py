"""
实时选股信号生成器
基于当前市场数据，输出今日推荐持仓列表
可每周一开盘前运行，获取调仓建议
"""
import pandas as pd
import akshare as ak
from datetime import datetime, timedelta
from config import (
    DATA_DIR,
    HOLD_COUNT,
    UNIVERSE_SIZE,
    MARKET_CAP_MIN,
    MARKET_CAP_MAX,
    MIN_DAILY_AMOUNT,
    MA_SHORT,
    MA_LONG,
    BEAR_POSITION_RATIO,
    INITIAL_CASH,
)

REVERSAL_PERIOD = 5
TURNOVER_PERIOD = 20
CANDIDATE_MULTIPLIER = 2
REVERSAL_WEIGHT = 0.5
TURNOVER_WEIGHT = 0.3
CAP_WEIGHT = 0.2


def get_fresh_index_data():
    """获取最新沪深300数据判断大盘状态"""
    try:
        df = ak.stock_zh_index_daily(symbol="sh000300")
        if "date" not in df.columns and df.index.name == "date":
            df = df.reset_index()
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").tail(MA_LONG + 10)
        return df
    except Exception as err:
        print(f"获取指数数据失败: {err}")
        return pd.DataFrame()


def check_market_timing(index_df):
    """判断当前大盘状态"""
    if index_df.empty or len(index_df) < MA_LONG:
        return "unknown", 1.0

    ma_short = index_df["close"].tail(MA_SHORT).mean()
    ma_long = index_df["close"].tail(MA_LONG).mean()

    if ma_short < ma_long:
        return "熊市（减仓）", BEAR_POSITION_RATIO
    return "牛市（满仓）", 1.0


def _code_to_secid(code):
    """股票代码转东方财富 secid 格式"""
    if code.startswith(("6", "9")):
        return f"1.{code}"
    return f"0.{code}"


def fetch_batch_realtime(codes):
    """批量获取最新收盘价（东方财富 datacenter 接口，稳定可靠）
    返回 {code: {price, amount, turnover}} 字典
    """
    import requests
    import time

    result = {}
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
        "Referer": "https://data.eastmoney.com/",
    })

    url = "https://datacenter-web.eastmoney.com/api/data/v1/get"
    batch_size = 50

    for i in range(0, len(codes), batch_size):
        batch = codes[i:i + batch_size]
        secucodes = ",".join(
            f'"{c}.{"SH" if c.startswith(("6","9")) else "SZ"}"' for c in batch
        )
        params = {
            "reportName": "RPT_VALUEANALYSIS_DET",
            "columns": "SECUCODE,CLOSE_PRICE,TOTAL_MARKET_CAP,TRADE_DATE",
            "filter": f"(SECUCODE in ({secucodes}))",
            "pageSize": batch_size,
            "sortColumns": "TRADE_DATE",
            "sortTypes": "-1",
        }
        try:
            resp = session.get(url, params=params, timeout=20)
            data = resp.json().get("result")
            if not data:
                continue
            latest_date = None
            for item in data.get("data", []):
                trade_date = item.get("TRADE_DATE", "")
                if latest_date is None:
                    latest_date = trade_date
                if trade_date != latest_date:
                    continue
                secucode = item.get("SECUCODE", "")
                code = secucode.split(".")[0]
                price = item.get("CLOSE_PRICE")
                cap = item.get("TOTAL_MARKET_CAP", 0)
                if code and price:
                    result[code] = {
                        "price": float(price),
                        "amount": float(cap) * 0.01,
                        "turnover": 0,
                    }
        except Exception:
            pass
        time.sleep(0.5)

    session.close()
    return result


def get_fresh_stock_data(code, days=60):
    """获取单只股票最新行情"""
    end = datetime.now().strftime("%Y%m%d")
    start = (datetime.now() - timedelta(days=days * 2)).strftime("%Y%m%d")
    try:
        df = ak.stock_zh_a_hist(
            symbol=code, period="daily",
            start_date=start, end_date=end, adjust="qfq"
        )
        if df.empty:
            return pd.DataFrame()
        col_map = {
            "日期": "date", "开盘": "open", "收盘": "close",
            "最高": "high", "最低": "low", "成交量": "volume",
            "成交额": "amount", "换手率": "turnover",
        }
        df = df.rename(columns=col_map)
        df["date"] = pd.to_datetime(df["date"])
        return df.tail(days)
    except Exception:
        return pd.DataFrame()


def generate_signals(portfolio_value=INITIAL_CASH):
    """生成今日调仓信号"""
    print("=" * 60)
    print(f"  A股小市值多因子 选股信号")
    print(f"  生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 60)

    print("\n[1/4] 检查大盘状态...")
    index_df = get_fresh_index_data()
    market_state, position_ratio = check_market_timing(index_df)
    print(f"  大盘状态: {market_state}")
    print(f"  目标仓位: {position_ratio * 100:.0f}%")

    print("\n[2/4] 加载候选股票...")
    from data_fetcher import get_market_cap_data, get_total_shares, download_all_klines
    from filters import filter_st, filter_pe, filter_market_cap

    market_cap_df = get_market_cap_data()
    filtered = filter_st(market_cap_df)
    filtered = filter_pe(filtered)
    filtered = filter_market_cap(filtered)
    filtered = filtered[~filtered["code"].str.startswith("92")]
    candidates = filtered.nsmallest(UNIVERSE_SIZE, "market_cap")

    shares_data = get_total_shares()
    candidate_codes = candidates["code"].tolist()
    print(f"  候选股票: {len(candidates)} 只")

    print("\n[2.5/4] 更新行情缓存...")
    download_all_klines(candidate_codes, delay=0.3, update_stale=True)

    print("\n[3/4] 获取实时行情并计算因子...")
    total = len(candidate_codes)

    realtime_prices = fetch_batch_realtime(candidate_codes)
    print(f"  获取到 {len(realtime_prices)} 只实时行情")

    scored_stocks = []
    for i, code in enumerate(candidate_codes):
        if (i + 1) % 50 == 0:
            print(f"  处理进度: {i+1}/{total}")

        if code not in realtime_prices:
            continue
        rt = realtime_prices[code]
        current_price = rt["price"]
        if current_price <= 0:
            continue

        total_shares_val = shares_data.get(code, 0)
        if total_shares_val <= 0:
            continue

        estimated_cap = current_price * total_shares_val

        kline_path = DATA_DIR / f"kline_{code}.csv"
        if kline_path.exists():
            df = pd.read_csv(kline_path, parse_dates=["date"])
            df = df.tail(TURNOVER_PERIOD + REVERSAL_PERIOD + 5)
        else:
            df = get_fresh_stock_data(code, days=TURNOVER_PERIOD + REVERSAL_PERIOD + 10)

        if df.empty or len(df) < REVERSAL_PERIOD + 1:
            continue

        ref_price = df["close"].iloc[-REVERSAL_PERIOD - 1]
        if ref_price > 0:
            reversal = current_price / ref_price - 1
        else:
            reversal = 0

        avg_volume = df["volume"].tail(TURNOVER_PERIOD).mean() if len(df) >= TURNOVER_PERIOD else 0

        name_row = market_cap_df[market_cap_df["code"] == code]
        name = name_row["name"].iloc[0] if not name_row.empty else code

        scored_stocks.append({
            "code": code,
            "name": name,
            "price": current_price,
            "market_cap": estimated_cap / 1e8,
            "reversal": reversal,
            "avg_volume": avg_volume,
        })

    if not scored_stocks:
        print("错误: 无有效候选股票")
        return

    df_scored = pd.DataFrame(scored_stocks)
    df_scored = df_scored.nsmallest(HOLD_COUNT * CANDIDATE_MULTIPLIER, "market_cap")

    rev_min, rev_max = df_scored["reversal"].min(), df_scored["reversal"].max()
    vol_min, vol_max = df_scored["avg_volume"].min(), df_scored["avg_volume"].max()
    cap_min, cap_max = df_scored["market_cap"].min(), df_scored["market_cap"].max()

    def calc_scores(row):
        rev_s = (rev_max - row["reversal"]) / (rev_max - rev_min) if rev_max != rev_min else 0.5
        vol_s = (vol_max - row["avg_volume"]) / (vol_max - vol_min) if vol_max != vol_min else 0.5
        cap_s = (cap_max - row["market_cap"]) / (cap_max - cap_min) if cap_max != cap_min else 0.5
        total = REVERSAL_WEIGHT * rev_s + TURNOVER_WEIGHT * vol_s + CAP_WEIGHT * cap_s
        return pd.Series({"reversal_score": rev_s, "turnover_score": vol_s, "cap_score": cap_s, "score": total})

    df_scored[["reversal_score", "turnover_score", "cap_score", "score"]] = df_scored.apply(calc_scores, axis=1)
    df_scored = df_scored.nlargest(HOLD_COUNT, "score")

    print(f"\n[4/4] 输出调仓建议")
    print("=" * 60)
    print(f"  推荐持仓 ({HOLD_COUNT} 只):")
    print("-" * 60)

    available_value = portfolio_value * position_ratio
    per_stock = available_value / HOLD_COUNT

    print(f"{'序号':<4}{'代码':<8}{'名称':<10}{'现价':<8}{'市值(亿)':<9}{'建议股数':<8}{'金额':<10}")
    print("-" * 60)

    total_invested = 0
    for i, (_, row) in enumerate(df_scored.iterrows(), 1):
        shares = int(per_stock / row["price"] / 100) * 100
        amount = shares * row["price"]
        total_invested += amount
        print(f"  {i:<3}{row['code']:<8}{row['name']:<10}"
              f"¥{row['price']:<7.2f}{row['market_cap']:<8.1f}"
              f"{shares:<8}{amount:>9,.0f}")

    print("-" * 60)
    print(f"  总投入: ¥{total_invested:,.0f} / ¥{available_value:,.0f}")
    print(f"  剩余现金: ¥{portfolio_value - total_invested:,.0f}")
    print("=" * 60)

    output_path = DATA_DIR / "latest_signal.csv"
    df_scored[["code", "name", "price", "market_cap", "reversal_score", "turnover_score", "cap_score", "score"]].to_csv(
        output_path, index=False
    )
    print(f"\n信号已保存至: {output_path}")


def get_latest_signal_data():
    """读取最新信号数据，供 Web 界面使用"""
    signal_path = DATA_DIR / "latest_signal.csv"
    if not signal_path.exists():
        return None

    import os
    mtime = os.path.getmtime(signal_path)
    generated_at = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")

    df = pd.read_csv(signal_path, dtype={"code": str})
    index_df = get_fresh_index_data()
    market_state, position_ratio = check_market_timing(index_df)

    return {
        "generated_at": generated_at,
        "market_state": market_state,
        "position_ratio": position_ratio,
        "stocks": df.to_dict("records"),
    }


if __name__ == "__main__":
    generate_signals()
