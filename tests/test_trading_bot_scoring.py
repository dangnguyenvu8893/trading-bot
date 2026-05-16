from trading_bot.config import BotConfig
from trading_bot.scoring.engine import score_symbol


def _klines(n=120):
    rows = []
    price = 100.0
    for i in range(n):
        price += 0.05
        rows.append({"open": str(price - 0.1), "high": str(price + 0.2), "low": str(price - 0.2), "close": str(price), "volume": "1000"})
    return rows


def test_score_symbol_returns_entry_plan():
    plan = score_symbol(
        "BTC-USDT",
        {"lastPrice": "106", "bidPrice": "105.99", "askPrice": "106.01"},
        {"bids": [[105.9, 10]], "asks": [[106.1, 10]]},
        _klines(),
        BotConfig(),
    )
    assert plan.symbol == "BTC-USDT"
    assert plan.side in {"LONG", "SHORT"}
    assert plan.entry > 0
    assert len(plan.take_profits) == 3
    assert plan.final_entry_score >= 0
