"""
小市值 + 多因子轮动策略
核心逻辑：
1. 从候选池中按实时市值排名取最小的 N*2 只
2. 用短期反转(50%) + 低换手率(30%) + 市值权重(20%) 复合打分
3. 选出得分最高的 N 只等权持有
4. 每周一调仓，大盘 MA20<MA60 时减仓至 60%
5. 无止损（周频调仓本身即退出机制）
"""
import backtrader as bt
from config import (
    HOLD_COUNT,
    REBALANCE_WEEKDAY,
    MA_SHORT,
    MA_LONG,
    BEAR_POSITION_RATIO,
)

REVERSAL_PERIOD = 5
TURNOVER_PERIOD = 20
CANDIDATE_MULTIPLIER = 2
REVERSAL_WEIGHT = 0.5
TURNOVER_WEIGHT = 0.3
CAP_WEIGHT = 0.2


class SmallCapRotation(bt.Strategy):
    """小市值多因子轮动策略"""

    params = (
        ("hold_count", HOLD_COUNT),
        ("rebalance_weekday", REBALANCE_WEEKDAY),
        ("ma_short", MA_SHORT),
        ("ma_long", MA_LONG),
        ("bear_ratio", BEAR_POSITION_RATIO),
        ("shares_data", None),
    )

    def __init__(self):
        self.index_data = self.datas[0]
        self.ma_short = bt.indicators.SMA(
            self.index_data.close, period=self.p.ma_short
        )
        self.ma_long = bt.indicators.SMA(
            self.index_data.close, period=self.p.ma_long
        )
        self.rebalance_day = None
        self.stock_datas = {d._name: d for d in self.datas[1:]}

    def next(self):
        today = self.index_data.datetime.date(0)

        if today.weekday() != self.p.rebalance_weekday:
            return
        if self.rebalance_day == today:
            return
        self.rebalance_day = today

        is_bear = self.ma_short[0] < self.ma_long[0]
        target_ratio = self.p.bear_ratio if is_bear else 1.0

        self.rebalance(target_ratio)


    def rebalance(self, target_ratio):
        """多因子选股：小市值 + 反转 + 低换手"""
        if not self.p.shares_data:
            return

        candidates = []
        for code, data in self.stock_datas.items():
            if len(data) < TURNOVER_PERIOD + 1:
                continue
            if data.close[0] <= 0:
                continue
            shares = self.p.shares_data.get(code, 0)
            if shares <= 0:
                continue
            estimated_cap = data.close[0] * shares
            candidates.append((code, estimated_cap, data))

        if not candidates:
            return

        candidates.sort(key=lambda x: x[1])
        pool_size = self.p.hold_count * CANDIDATE_MULTIPLIER
        small_cap_pool = candidates[:pool_size]

        scored = []
        caps = [c[1] for c in small_cap_pool]
        cap_min, cap_max = min(caps), max(caps)

        for code, cap, data in small_cap_pool:
            reversal = self._calc_reversal(data)
            turnover = self._calc_avg_turnover(data)
            cap_score = (cap_max - cap) / (cap_max - cap_min) if cap_max != cap_min else 0.5
            scored.append((code, reversal, turnover, cap_score))

        if not scored:
            return

        reversals = [s[1] for s in scored]
        turnovers = [s[2] for s in scored]
        rev_min, rev_max = min(reversals), max(reversals)
        turn_min, turn_max = min(turnovers), max(turnovers)

        ranked = []
        for code, rev, turn, cap_s in scored:
            rev_score = (rev_max - rev) / (rev_max - rev_min) if rev_max != rev_min else 0.5
            turn_score = (turn_max - turn) / (turn_max - turn_min) if turn_max != turn_min else 0.5
            composite = (REVERSAL_WEIGHT * rev_score
                        + TURNOVER_WEIGHT * turn_score
                        + CAP_WEIGHT * cap_s)
            ranked.append((code, composite))

        ranked.sort(key=lambda x: x[1], reverse=True)
        target_codes = [item[0] for item in ranked[: self.p.hold_count]]
        target_set = set(target_codes)

        for code, data in self.stock_datas.items():
            position = self.getposition(data)
            if code not in target_set and position.size > 0:
                self.close(data)

        if not target_set:
            return

        portfolio_value = self.broker.getvalue() * target_ratio
        per_stock_value = portfolio_value / len(target_set)

        for code in target_codes:
            data = self.stock_datas[code]
            if len(data) == 0 or data.close[0] <= 0:
                continue
            target_size = int(per_stock_value / data.close[0] / 100) * 100
            current_size = self.getposition(data).size

            diff = target_size - current_size
            if diff > 100:
                self.buy(data, size=diff)
            elif diff < -100:
                self.sell(data, size=abs(diff))

    def _calc_reversal(self, data):
        """5日涨跌幅（反转因子：跌得多的得分高）"""
        if data.close[-REVERSAL_PERIOD] <= 0:
            return 0
        return data.close[0] / data.close[-REVERSAL_PERIOD] - 1

    def _calc_avg_turnover(self, data):
        """20日平均成交量（低换手因子：量小的得分高）"""
        total = 0
        for i in range(TURNOVER_PERIOD):
            total += data.volume[-i]
        return total / TURNOVER_PERIOD

