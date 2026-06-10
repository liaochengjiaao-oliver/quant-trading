"""
量化交易 Web 应用
Flask 服务，提供可视化界面操作所有功能
"""
import matplotlib
matplotlib.use("Agg")

import os
import threading
from datetime import datetime
from flask import Flask, render_template, request, jsonify, redirect, url_for

from config import DATA_DIR, INITIAL_CASH, HOLD_COUNT
from portfolio_tracker import load_portfolio, save_portfolio, record_buy, record_sell, get_rebalance_data
from risk_monitor import check_market_state, get_risk_data
from signal_generator import get_latest_signal_data, fetch_batch_realtime

app = Flask(__name__)

_task_status = {"signal": "idle", "backtest": "idle"}


@app.route("/")
def dashboard():
    portfolio = load_portfolio()
    positions = portfolio.get("positions", {})
    cash = portfolio["cash"]

    cost_value = sum(info["shares"] * info["cost"] for info in positions.values())

    market_value = cost_value
    holdings_pnl = []
    if positions:
        codes = list(positions.keys())
        realtime = fetch_batch_realtime(codes)
        market_value = 0
        for code, info in positions.items():
            price = realtime.get(code, {}).get("price", info["cost"])
            value = info["shares"] * price
            pnl_pct = (price / info["cost"] - 1) if info["cost"] > 0 else 0
            market_value += value
            holdings_pnl.append({
                "code": code,
                "price": price,
                "cost": info["cost"],
                "shares": info["shares"],
                "value": value,
                "pnl_pct": pnl_pct,
            })
        holdings_pnl.sort(key=lambda x: x["pnl_pct"], reverse=True)

    total_value = cash + market_value
    total_pnl = total_value - INITIAL_CASH
    total_pnl_pct = total_pnl / INITIAL_CASH

    market = check_market_state()

    signal_data = get_latest_signal_data()
    signal_time = signal_data["generated_at"] if signal_data else "未生成"

    return render_template("dashboard.html",
        total_value=total_value,
        cash=cash,
        market_value=market_value,
        cost_value=cost_value,
        position_count=len(positions),
        market=market,
        signal_time=signal_time,
        hold_count=HOLD_COUNT,
        total_pnl=total_pnl,
        total_pnl_pct=total_pnl_pct,
        holdings_pnl=holdings_pnl,
        initial_cash=INITIAL_CASH,
    )


@app.route("/signal")
def signal_page():
    signal_data = get_latest_signal_data()
    return render_template("signal.html",
        signal_data=signal_data,
        task_status=_task_status["signal"],
    )


@app.route("/signal/generate", methods=["POST"])
def signal_generate():
    if _task_status["signal"] == "running":
        return jsonify({"status": "already_running"})

    def run_signal():
        _task_status["signal"] = "running"
        try:
            from signal_generator import generate_signals
            generate_signals()
            _task_status["signal"] = "done"
        except Exception as err:
            _task_status["signal"] = f"error: {err}"

    threading.Thread(target=run_signal, daemon=True).start()
    return jsonify({"status": "started"})


@app.route("/signal/status")
def signal_status():
    return jsonify({"status": _task_status["signal"]})


@app.route("/rebalance")
def rebalance_page():
    data = get_rebalance_data()
    return render_template("rebalance.html", data=data)


@app.route("/rebalance/execute", methods=["POST"])
def rebalance_execute():
    data = get_rebalance_data()
    if not data:
        return redirect(url_for("rebalance_page"))

    for item in data["to_sell"]:
        record_sell(item["code"], item["shares"], item["cost"])

    portfolio = load_portfolio()
    buy_list = data["to_buy"]
    bought = []
    if buy_list:
        per_stock = portfolio["cash"] / len(buy_list)
        for item in buy_list:
            shares = int(per_stock / item["price"] / 100) * 100
            if shares >= 100:
                record_buy(item["code"], shares, item["price"])
                bought.append({"code": item["code"], "shares": shares, "price": item["price"]})

    _save_rebalance_history(data["to_sell"], bought)
    return redirect(url_for("portfolio_page"))


def _save_rebalance_history(sold, bought):
    """记录调仓快照"""
    import json
    history_path = DATA_DIR / "rebalance_history.json"
    history = []
    if history_path.exists():
        with open(history_path) as f:
            history = json.load(f)

    portfolio = load_portfolio()
    positions = portfolio.get("positions", {})
    codes = list(positions.keys())
    realtime = fetch_batch_realtime(codes) if codes else {}
    market_value = sum(
        positions[c]["shares"] * realtime.get(c, {}).get("price", positions[c]["cost"])
        for c in positions
    )
    total_value = portfolio["cash"] + market_value

    history.append({
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "total_value": round(total_value, 2),
        "cash": portfolio["cash"],
        "market_value": round(market_value, 2),
        "position_count": len(positions),
        "sold": sold,
        "bought": bought,
    })

    with open(history_path, "w") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)


@app.route("/portfolio")
def portfolio_page():
    portfolio = load_portfolio()
    return render_template("portfolio.html", portfolio=portfolio)


@app.route("/portfolio/buy", methods=["POST"])
def portfolio_buy():
    code = request.form["code"].strip()
    shares = int(request.form["shares"])
    price = float(request.form["price"])
    record_buy(code, shares, price)
    return redirect(url_for("portfolio_page"))


@app.route("/portfolio/sell", methods=["POST"])
def portfolio_sell():
    code = request.form["code"].strip()
    shares = int(request.form["shares"])
    price = float(request.form["price"])
    record_sell(code, shares, price)
    return redirect(url_for("portfolio_page"))


@app.route("/portfolio/init", methods=["POST"])
def portfolio_init():
    cash = float(request.form.get("cash", INITIAL_CASH))
    portfolio = {"cash": cash, "positions": {}}
    save_portfolio(portfolio)
    return redirect(url_for("portfolio_page"))


@app.route("/risk")
def risk_page():
    data = get_risk_data()
    return render_template("risk.html", data=data)


@app.route("/backtest")
def backtest_page():
    img_path = os.path.join(os.path.dirname(__file__), "backtest_result.png")
    has_image = os.path.exists(img_path)
    return render_template("backtest.html",
        has_image=has_image,
        task_status=_task_status["backtest"],
    )


@app.route("/backtest/run", methods=["POST"])
def backtest_run():
    if _task_status["backtest"] == "running":
        return jsonify({"status": "already_running"})

    def run_bt():
        _task_status["backtest"] = "running"
        try:
            from backtest import run_backtest
            run_backtest()
            _task_status["backtest"] = "done"
        except Exception as err:
            _task_status["backtest"] = f"error: {err}"

    threading.Thread(target=run_bt, daemon=True).start()
    return jsonify({"status": "started"})


@app.route("/backtest/status")
def backtest_status():
    return jsonify({"status": _task_status["backtest"]})


@app.route("/backtest/image")
def backtest_image():
    from flask import send_file
    img_path = os.path.join(os.path.dirname(__file__), "backtest_result.png")
    if os.path.exists(img_path):
        return send_file(img_path, mimetype="image/png")
    return "", 404


@app.route("/history")
def history_page():
    import json
    history_path = DATA_DIR / "rebalance_history.json"
    history = []
    if history_path.exists():
        with open(history_path) as f:
            history = json.load(f)

    dates = [r["date"] for r in history]
    nav_values = [round(r["total_value"] / INITIAL_CASH, 4) for r in history]

    return render_template("history.html",
        history=history,
        dates=dates,
        nav_values=nav_values,
        initial_cash=INITIAL_CASH,
    )


@app.route("/guide")
def guide_page():
    return render_template("guide.html")


@app.route("/refresh", methods=["POST"])
def refresh_data():
    def run_refresh():
        from refresh_data import refresh_market_cap, refresh_index, refresh_all_klines
        refresh_market_cap()
        refresh_index()
        refresh_all_klines()

    threading.Thread(target=run_refresh, daemon=True).start()
    return jsonify({"status": "started"})


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
