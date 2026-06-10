"""
股票过滤器
剔除不符合条件的股票，返回候选池
"""
import pandas as pd
from config import (
    MARKET_CAP_MIN,
    MARKET_CAP_MAX,
    MIN_DAILY_AMOUNT,
    MIN_LIST_DAYS,
    PE_MIN,
)


def filter_st(df):
    """剔除 ST / *ST 股票"""
    mask = df["name"].str.contains("ST", case=False, na=False)
    return df[~mask]


def filter_new_stock(df, today, listing_dates):
    """剔除上市不满 MIN_LIST_DAYS 天的次新股"""
    if listing_dates is None or listing_dates.empty:
        return df
    merged = df.merge(listing_dates, on="code", how="left")
    merged["list_date"] = pd.to_datetime(merged["list_date"], errors="coerce")
    today_dt = pd.to_datetime(today)
    mask = (today_dt - merged["list_date"]).dt.days >= MIN_LIST_DAYS
    return merged[mask][df.columns]


def filter_market_cap(df):
    """保留市值在 [MARKET_CAP_MIN, MARKET_CAP_MAX] 范围内的股票"""
    return df[
        (df["market_cap"] >= MARKET_CAP_MIN)
        & (df["market_cap"] <= MARKET_CAP_MAX)
    ]


def filter_pe(df):
    """保留 PE > 0 的盈利公司"""
    return df[df["pe"] > PE_MIN]


def filter_liquidity(df):
    """剔除日均成交额不足的股票"""
    return df[df["avg_amount"] >= MIN_DAILY_AMOUNT]


def apply_all_filters(df, today=None, listing_dates=None):
    """依次应用所有过滤条件"""
    df = filter_st(df)
    df = filter_pe(df)
    df = filter_market_cap(df)
    df = filter_liquidity(df)
    if today and listing_dates is not None:
        df = filter_new_stock(df, today, listing_dates)
    return df


def select_smallest_cap(df, count):
    """从候选池中选出市值最小的 N 只股票"""
    return df.nsmallest(count, "market_cap")
