# A股小市值轮动量化交易系统

基于 **小市值 + 反转 + 低换手** 三因子策略的 A 股量化交易辅助系统。提供 Web 可视化界面，支持选股信号生成、调仓建议、持仓管理、风险监控和历史回测。

## 功能概览

| 功能 | 说明 |
|------|------|
| 仪表盘 | 总资产、实时盈亏、大盘状态一览 |
| 选股信号 | 三因子打分，每周推荐 30 只股票 |
| 调仓建议 | 对比持仓与信号，一键模拟执行 |
| 持仓管理 | 手动记录买卖，跟踪成本和盈亏 |
| 风险监控 | 牛熊判断、仓位预警、个股亏损预警 |
| 历史回测 | 2020-2025 历史数据验证策略表现 |
| 调仓历史 | 每次调仓记录和净值曲线 |

## 策略逻辑

1. 筛选市值 15-60 亿、PE>0、非 ST、日均成交额>500 万的 A 股
2. 取市值最小的 200 只作为候选池
3. 三因子打分：**近5天跌幅（50%）+ 低换手率（30%）+ 小市值（20%）**
4. 选出得分最高的 30 只，等权持有
5. 每周一调仓
6. 沪深300 MA20 < MA60 时判定熊市，仓位降至 60%

## 快速开始

### 环境要求

- Python 3.8+
- macOS / Linux / Windows

### 安装

```bash
# 1. 克隆仓库
git clone https://github.com/liaochengjiaao-oliver/quant-trading.git
cd quant-trading

# 2. （推荐）创建虚拟环境
python3 -m venv venv
source venv/bin/activate        # macOS / Linux
# venv\Scripts\activate         # Windows

# 3. 安装依赖
pip install -r requirements.txt
```

### 启动

```bash
python3 app.py
```

浏览器打开 **http://localhost:5000** 即可使用。

### 初始化资金

进入「持仓管理」页面，输入初始资金（建议 10 万以上），点击「重新初始化」。

## 每周操作流程

**建议时间：每周一早上 9:00-9:15（开盘前）**

1. 查看大盘状态和风险 → **风险监控**
2. 点击「生成信号」，等待 1-2 分钟 → **选股信号**
3. 查看买卖建议 → **调仓建议**
4. 点击「一键模拟执行」（模拟盘）或在券商 APP 下单后手动录入（实盘）
5. 实盘用户在「持仓管理」记录实际成交

## 项目结构

```
quant-trading/
├── app.py               # Web 主应用（启动入口）
├── main.py              # 命令行入口
├── config.py            # 参数配置
├── signal_generator.py  # 选股信号生成
├── portfolio_tracker.py # 持仓管理
├── risk_monitor.py      # 风险监控
├── backtest.py          # 回测引擎
├── strategy.py          # 策略核心逻辑
├── data_fetcher.py      # 数据获取（带缓存+重试）
├── filters.py           # 股票过滤条件
├── analyzers.py         # 回测分析器
├── refresh_data.py      # 数据刷新
├── templates/           # 网页模板
├── static/              # 静态资源
└── data/                # 数据文件（自动生成）
```

## 配置说明

所有参数集中在 `config.py`，可按需调整：

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `INITIAL_CASH` | 1,000,000 | 初始资金（元） |
| `HOLD_COUNT` | 30 | 持仓股票数量 |
| `MARKET_CAP_MIN` | 15 亿 | 最低市值 |
| `MARKET_CAP_MAX` | 60 亿 | 最高市值 |
| `COMMISSION_RATE` | 万二 | 佣金费率 |
| `STAMP_TAX_RATE` | 千一 | 印花税（卖出） |
| `BEAR_POSITION_RATIO` | 0.6 | 熊市仓位比例 |

## 命令行方式（备用）

```bash
python3 main.py refresh      # 更新数据
python3 main.py risk         # 风险检查
python3 main.py signal       # 生成信号
python3 main.py rebalance    # 调仓建议
python3 main.py portfolio    # 查看持仓
```

## 注意事项

- 数据来源：东方财富 API，每次生成信号时自动获取最新收盘价
- 资金建议：**最低 10 万元**，建议 50-100 万
- 最大回撤约 30%（历史回测），实盘可能更大
- **严格按等权分配，不要在单只股票上加仓**
- 回测收益不代表未来表现，本系统仅供辅助决策

## 风险提示

> 本系统仅供学习和辅助决策使用，不构成投资建议。股市有风险，投资需谨慎。

## License

MIT
