# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A股小市值多因子轮动量化交易系统。策略核心：从小市值股票池中用反转+低换手+市值三因子打分选股，每周一调仓，大盘择时控制仓位。提供 Flask Web 界面一站式操作。

## Commands

```bash
# Web 应用（推荐方式）
pip3 install flask backtrader akshare pandas matplotlib numpy
python3 app.py
# 浏览器打开 http://localhost:5000

# 命令行方式（仍可用）
python3 main.py refresh      # 更新行情数据
python3 main.py risk         # 检查风险状态
python3 main.py signal       # 生成选股信号
python3 main.py rebalance    # 对比持仓生成调仓建议
python3 main.py portfolio    # 查看持仓

# 回测（需要网络，首次运行约5分钟）
python3 backtest.py
```

## Architecture

```
用户浏览器 → app.py (Flask) → 各模块 → 东方财富 API / 本地CSV缓存
```

### 核心模块

- **app.py** — Flask Web 主应用，所有路由和页面渲染
- **config.py** — 所有可调参数的唯一来源
- **data_fetcher.py** — 数据获取层。主源 eastmoney datacenter API，备源腾讯。缓存为 `data/kline_*.csv`，超过1天自动刷新。带3次重试机制
- **signal_generator.py** — 实盘选股信号生成。用 datacenter 接口获取实时收盘价，本地缓存计算因子。输出因子明细（反转/换手/市值分数）
- **strategy.py** — backtrader Strategy 类。三因子打分 + MA20/MA60择时。**无止损**，周频调仓是退出机制
- **backtest.py** — 回测引擎，输出净值曲线+回撤图
- **portfolio_tracker.py** — JSON 持仓记录 + 调仓建议生成
- **risk_monitor.py** — 实时风险检查：大盘状态、个股亏损、集中度

### Web 页面

| 路由 | 功能 |
|------|------|
| `/` | 仪表盘：总资产、实时盈亏、持仓明细 |
| `/signal` | 选股信号 + 三因子得分明细 |
| `/rebalance` | 调仓建议 + 一键模拟执行 |
| `/portfolio` | 持仓管理（买入/卖出/初始化） |
| `/risk` | 风险监控（大盘状态、个股预警） |
| `/history` | 调仓历史 + 收益曲线图 |
| `/backtest` | 回测净值曲线 + 回撤图 |
| `/guide` | 使用指南 |

### 数据文件（data/）

- `kline_*.csv` — 个股日线缓存（自动过期更新）
- `market_cap.csv` — 市值数据（自动过期更新）
- `total_shares.csv` — 总股本快照
- `latest_signal.csv` — 最新选股结果（含因子分数）
- `my_portfolio.json` — 持仓记录
- `rebalance_history.json` — 调仓历史快照

## Key Constraints

- `matplotlib.use("Agg")` 必须在 app.py 最顶部（macOS Flask 后台线程会崩溃）
- 东方财富 push2 接口易被限流，优先用 datacenter-web 接口
- 批量请求间需 `time.sleep(0.3-0.5)` 避免封 IP
- 回测 2020-2021 期间收益为 0% 是已知数据限制
- A股规则：T+1、涨跌停10%/20%、最小交易单位100股

## Strategy Parameters

回测结果: 35.8% 总收益 (2020-2025), 年化 6.07%, Sharpe 0.717, 最大回撤 29.7%

- 持仓 30 只，候选池 200 只，市值 15-60 亿
- 因子权重：反转 50%、低换手 30%、小市值 20%
- 择时：MA20 < MA60 → 熊市仓位 60%
- 已排除方案：追踪止损、波动率因子、趋势过滤、双周调仓、得分加权持仓
