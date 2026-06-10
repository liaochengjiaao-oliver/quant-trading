from pathlib import Path

# === 路径 ===
PROJECT_DIR = Path(__file__).parent
DATA_DIR = PROJECT_DIR / "data"

# === 回测时间范围 ===
START_DATE = "2020-01-01"
END_DATE = "2025-06-01"

# === 交易成本 ===
COMMISSION_RATE = 0.0002  # 佣金万二
STAMP_TAX_RATE = 0.001  # 印花税千一（卖出）
SLIPPAGE_RATE = 0.003  # 滑点 0.3%

# === 策略参数 ===
HOLD_COUNT = 30  # 持仓股票数量
UNIVERSE_SIZE = 200  # 候选池大小（从中动态选 HOLD_COUNT 只）
REBALANCE_WEEKDAY = 0  # 周一调仓 (0=Monday)
MARKET_CAP_MIN = 15e8  # 最低市值 15 亿
MARKET_CAP_MAX = 60e8  # 最高市值 60 亿
MIN_DAILY_AMOUNT = 500e4  # 最低日均成交额 500 万
MIN_LIST_DAYS = 60  # 上市至少 60 天
PE_MIN = 0  # PE > 0（盈利）

# === 大盘择时 ===
MA_SHORT = 20  # 短期均线
MA_LONG = 60  # 长期均线
BEAR_POSITION_RATIO = 0.6  # 熊市减仓至 60%

# === 资金 ===
INITIAL_CASH = 1_000_000  # 初始资金 100 万
