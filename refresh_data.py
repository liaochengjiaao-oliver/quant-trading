"""
数据刷新模块
更新所有已缓存的股票行情至最新交易日
每周一开盘前运行，确保 signal_generator 使用最新数据
"""
import time
import pandas as pd
from datetime import datetime
from config import DATA_DIR
from data_fetcher import _fetch_kline_eastmoney, _KLINE_COL_MAP


def refresh_all_klines():
    """刷新所有已缓存的 kline 数据到最新日期"""
    kline_files = sorted(DATA_DIR.glob("kline_*.csv"))
    if not kline_files:
        print("无缓存数据需要刷新")
        return

    today = datetime.now().strftime("%Y-%m-%d")
    total = len(kline_files)
    updated = 0
    failed = 0

    print(f"刷新 {total} 只股票数据至 {today}...")

    for i, path in enumerate(kline_files):
        code = path.stem.replace("kline_", "")

        try:
            existing = pd.read_csv(path, parse_dates=["date"])
            last_date = existing["date"].max().strftime("%Y-%m-%d")

            if last_date >= today:
                continue

            start = (existing["date"].max() + pd.Timedelta(days=1)).strftime("%Y%m%d")
            end = datetime.now().strftime("%Y%m%d")

            new_data = _fetch_kline_eastmoney(code, start, end)
            if new_data.empty:
                continue

            combined = pd.concat([existing, new_data], ignore_index=True)
            combined = combined.drop_duplicates(subset=["date"]).sort_values("date")
            combined.to_csv(path, index=False)
            updated += 1

        except Exception as err:
            failed += 1

        if (i + 1) % 20 == 0:
            print(f"  进度: {i+1}/{total} (更新{updated}, 失败{failed})")
            time.sleep(0.5)

        time.sleep(0.3)

    print(f"\n完成: 更新 {updated} 只, 跳过 {total - updated - failed} 只, 失败 {failed} 只")


def refresh_market_cap():
    """删除市值缓存，下次运行时自动重新获取"""
    cache_path = DATA_DIR / "market_cap.csv"
    if cache_path.exists():
        cache_path.unlink()
        print("已清除市值缓存，下次运行将获取最新数据")

    shares_path = DATA_DIR / "total_shares.csv"
    if shares_path.exists():
        shares_path.unlink()
        print("已清除总股本缓存")


def refresh_index():
    """删除指数缓存"""
    cache_path = DATA_DIR / "index_000300.csv"
    if cache_path.exists():
        cache_path.unlink()
        print("已清除沪深300指数缓存")


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "full":
        refresh_market_cap()
        refresh_index()
        refresh_all_klines()
    elif len(sys.argv) > 1 and sys.argv[1] == "klines":
        refresh_all_klines()
    else:
        print("用法:")
        print("  python refresh_data.py full    - 全量刷新（市值+指数+行情）")
        print("  python refresh_data.py klines  - 仅刷新行情数据")
        print("\n建议每周一开盘前运行 full 模式")
