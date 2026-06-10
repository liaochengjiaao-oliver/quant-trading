"""
A股数据获取模块
使用 akshare 获取日线行情和市值数据，本地缓存为 CSV
"""
import time
import requests
import pandas as pd
import akshare as ak
from config import DATA_DIR, START_DATE, END_DATE

DATA_DIR.mkdir(parents=True, exist_ok=True)

_HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://quote.eastmoney.com/",
}

# akshare stock_zh_a_hist 中文列名到英文的映射
_KLINE_COL_MAP = {
    "日期": "date",
    "开盘": "open",
    "收盘": "close",
    "最高": "high",
    "最低": "low",
    "成交量": "volume",
    "成交额": "amount",
    "振幅": "amplitude",
    "涨跌幅": "pct_change",
    "涨跌额": "change",
    "换手率": "turnover",
}


def get_stock_list():
    """获取全部 A 股代码和名称"""
    cache_path = DATA_DIR / "stock_list.csv"
    if cache_path.exists():
        return pd.read_csv(cache_path, dtype={"code": str})

    df = ak.stock_info_a_code_name()
    df.columns = ["code", "name"]
    df.to_csv(cache_path, index=False)
    return df


def _code_to_tx_symbol(code):
    """将纯数字代码转为腾讯接口格式（如 sz300030, sh600099）"""
    if code.startswith(("6", "9")):
        return f"sh{code}"
    return f"sz{code}"


def _fetch_kline_eastmoney(stock_code, start, end):
    """尝试通过 akshare (东方财富) 获取日线"""
    df = ak.stock_zh_a_hist(
        symbol=stock_code,
        period="daily",
        start_date=start.replace("-", ""),
        end_date=end.replace("-", ""),
        adjust="qfq",
    )
    if df.empty:
        return df
    df = df.rename(columns=_KLINE_COL_MAP)
    keep_cols = ["date", "open", "close", "high", "low",
                 "volume", "amount", "amplitude", "pct_change",
                 "change", "turnover"]
    df = df[[c for c in keep_cols if c in df.columns]]
    df["date"] = pd.to_datetime(df["date"])
    return df


def _fetch_kline_tencent(stock_code, start, end):
    """通过腾讯源获取日线（备用）"""
    symbol = _code_to_tx_symbol(stock_code)
    df = ak.stock_zh_a_hist_tx(
        symbol=symbol,
        start_date=start.replace("-", ""),
        end_date=end.replace("-", ""),
    )
    if df.empty:
        return df
    # 腾讯源的 amount 是成交量（手），转换为股数作为 volume
    df = df.rename(columns={"amount": "volume"})
    df["volume"] = df["volume"] * 100
    # 估算成交额 (元) = 成交量(股) * 收盘价
    df["amount"] = df["volume"] * df["close"]
    df["date"] = pd.to_datetime(df["date"])
    return df


def _is_cache_stale(cache_path, max_age_days=1):
    """检查缓存文件是否过期"""
    if not cache_path.exists():
        return True
    import os
    mtime = os.path.getmtime(cache_path)
    age_days = (time.time() - mtime) / 86400
    return age_days > max_age_days


def _retry_fetch(fetch_fn, retries=3, delay=2):
    """带重试的请求包装"""
    for attempt in range(retries):
        try:
            result = fetch_fn()
            if result is not None and not (isinstance(result, pd.DataFrame) and result.empty):
                return result
        except Exception:
            pass
        if attempt < retries - 1:
            time.sleep(delay * (attempt + 1))
    return pd.DataFrame()


def get_daily_kline(stock_code, start=START_DATE, end=END_DATE, force_update=False):
    """获取单只股票日线数据，缓存到本地

    优先使用东方财富源，失败时自动切换到腾讯源。
    force_update=True 时忽略缓存强制重新下载。
    """
    cache_path = DATA_DIR / f"kline_{stock_code}.csv"
    if cache_path.exists() and not force_update:
        df = pd.read_csv(cache_path, parse_dates=["date"])
        return df

    if stock_code.startswith("92"):
        return pd.DataFrame()

    df = _retry_fetch(lambda: _fetch_kline_eastmoney(stock_code, start, end))

    if df.empty:
        df = _retry_fetch(lambda: _fetch_kline_tencent(stock_code, start, end))

    if df.empty:
        return df

    df.to_csv(cache_path, index=False)
    return df


def get_market_cap_data():
    """获取目标市值范围内的股票市值和PE数据（最新交易日）

    使用东方财富 datacenter API，服务端直接过滤市值范围，
    按日期降序排列确保获取最新数据，稳定可靠。
    缓存超过1天自动重新获取。
    """
    cache_path = DATA_DIR / "market_cap.csv"
    if cache_path.exists() and not _is_cache_stale(cache_path):
        return pd.read_csv(cache_path, dtype={"code": str})

    from config import MARKET_CAP_MIN, MARKET_CAP_MAX

    url = "https://datacenter-web.eastmoney.com/api/data/v1/get"
    all_records = []
    page = 1
    session = requests.Session()
    session.headers.update(_HTTP_HEADERS)
    session.headers["Referer"] = "https://data.eastmoney.com/"

    cap_min = int(MARKET_CAP_MIN)
    cap_max = int(MARKET_CAP_MAX)
    latest_date = None

    while True:
        params = {
            "sortColumns": "TRADE_DATE,TOTAL_MARKET_CAP",
            "sortTypes": "-1,1",
            "pageSize": 500,
            "pageNumber": page,
            "reportName": "RPT_VALUEANALYSIS_DET",
            "columns": "SECUCODE,SECURITY_NAME_ABBR,TOTAL_MARKET_CAP,PE_TTM,TRADE_DATE",
            "filter": f'(TOTAL_MARKET_CAP>="{cap_min}")'
                      f'(TOTAL_MARKET_CAP<="{cap_max}")',
        }
        try:
            resp = session.get(url, params=params, timeout=20)
            data = resp.json()
        except Exception:
            break

        result_data = data.get("result")
        if not result_data:
            break
        records = result_data.get("data")
        if not records:
            break

        # 确定最新交易日，只保留该日数据
        if latest_date is None:
            latest_date = records[0]["TRADE_DATE"]

        page_records = [r for r in records if r["TRADE_DATE"] == latest_date]
        all_records.extend(page_records)

        # 如果本页出现了不同日期的数据，说明最新日期的数据已取完
        if len(page_records) < len(records):
            break

        page += 1
        time.sleep(0.2)

    session.close()

    if not all_records:
        raise RuntimeError("无法获取市值数据，请检查网络连接")

    result = pd.DataFrame(all_records)
    result = result.rename(columns={
        "SECUCODE": "secucode",
        "SECURITY_NAME_ABBR": "name",
        "TOTAL_MARKET_CAP": "market_cap",
        "PE_TTM": "pe",
    })
    result["code"] = result["secucode"].str.split(".").str[0]
    result["market_cap"] = pd.to_numeric(result["market_cap"], errors="coerce")
    result["pe"] = pd.to_numeric(result["pe"], errors="coerce")
    result = result.dropna(subset=["market_cap", "pe"])
    result["code"] = result["code"].astype(str).str.zfill(6)
    result = result[["code", "name", "market_cap", "pe"]]
    result.to_csv(cache_path, index=False)
    return result


def get_index_daily(symbol="000300", name="沪深300"):
    """获取指数日线数据用于大盘择时和基准对比"""
    cache_path = DATA_DIR / f"index_{symbol}.csv"
    if cache_path.exists():
        return pd.read_csv(cache_path, parse_dates=["date"])

    df = ak.stock_zh_index_daily(symbol=f"sh{symbol}")
    # 新版 akshare 已返回 ['date','open','high','low','close','volume'] 列，无需 reset_index
    if "date" not in df.columns and df.index.name == "date":
        df = df.reset_index()
    df["date"] = pd.to_datetime(df["date"])
    df = df[["date", "open", "high", "low", "close", "volume"]]
    df = df[(df["date"] >= START_DATE) & (df["date"] <= END_DATE)]
    df.to_csv(cache_path, index=False)
    return df


def get_total_shares():
    """获取全市场总股本数据（用于动态计算市值）

    返回 dict: code -> total_shares (股)
    """
    cache_path = DATA_DIR / "total_shares.csv"
    if cache_path.exists():
        df = pd.read_csv(cache_path, dtype={"code": str})
        return dict(zip(df["code"], df["total_shares"]))

    url = "https://datacenter-web.eastmoney.com/api/data/v1/get"
    all_records = []
    page = 1
    session = requests.Session()
    session.headers.update(_HTTP_HEADERS)
    session.headers["Referer"] = "https://data.eastmoney.com/"

    from config import MARKET_CAP_MIN, MARKET_CAP_MAX
    cap_min = int(MARKET_CAP_MIN)
    cap_max = int(MARKET_CAP_MAX)

    while True:
        params = {
            "sortColumns": "TOTAL_MARKET_CAP",
            "sortTypes": "1",
            "pageSize": 500,
            "pageNumber": page,
            "reportName": "RPT_VALUEANALYSIS_DET",
            "columns": "SECUCODE,TOTAL_MARKET_CAP,CLOSE_PRICE,TOTAL_SHARES",
            "filter": f'(TOTAL_MARKET_CAP>="{cap_min}")'
                      f'(TOTAL_MARKET_CAP<="{cap_max}")',
        }
        try:
            resp = session.get(url, params=params, timeout=20)
            data = resp.json()
        except Exception:
            break

        result_data = data.get("result")
        if not result_data:
            break
        records = result_data.get("data")
        if not records:
            break

        all_records.extend(records)
        total_pages = result_data.get("pages", 1)
        if page >= total_pages:
            break
        page += 1
        time.sleep(0.2)

    session.close()

    if not all_records:
        return {}

    df = pd.DataFrame(all_records)
    df["code"] = df["SECUCODE"].str.split(".").str[0].str.zfill(6)

    if "TOTAL_SHARES" in df.columns:
        df["total_shares"] = pd.to_numeric(df["TOTAL_SHARES"], errors="coerce")
    else:
        df["total_shares"] = (
            pd.to_numeric(df["TOTAL_MARKET_CAP"], errors="coerce")
            / pd.to_numeric(df["CLOSE_PRICE"], errors="coerce")
        )

    df = df.dropna(subset=["total_shares"])
    df = df[["code", "total_shares"]]
    df.to_csv(cache_path, index=False)
    return dict(zip(df["code"], df["total_shares"]))


def download_all_klines(stock_codes, delay=0.3, update_stale=False):
    """批量下载日线数据，带延迟避免被封

    update_stale=True 时会更新超过1天的旧缓存。
    """
    total = len(stock_codes)
    updated = 0
    for i, code in enumerate(stock_codes):
        cache_path = DATA_DIR / f"kline_{code}.csv"
        need_download = not cache_path.exists()
        if not need_download and update_stale:
            need_download = _is_cache_stale(cache_path)

        if not need_download:
            continue
        if (i + 1) % 20 == 0:
            print(f"  [{i+1}/{total}] 更新中...")
        get_daily_kline(code, force_update=True)
        updated += 1
        time.sleep(delay)

    if updated > 0:
        print(f"  数据更新完成（{updated} 只）")
    else:
        print("  数据已是最新")
