from trading_bot.bingx.client import BingXClient, BingXError
from trading_bot.config import BotConfig


class FakeResponse:
    def __init__(self, body):
        self._body = body

    def raise_for_status(self):
        return None

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, bodies):
        self.bodies = list(bodies)
        self.calls = 0

    def get(self, *args, **kwargs):
        self.calls += 1
        return FakeResponse(self.bodies.pop(0))


def test_public_get_retries_rate_limit_with_sleep(monkeypatch):
    sleeps = []
    monkeypatch.setattr("trading_bot.bingx.client.time.sleep", lambda seconds: sleeps.append(seconds))
    cfg = BotConfig(
        bingx_min_request_interval_sec=0,
        bingx_rate_limit_sleep_sec=3,
        bingx_max_retries=1,
    )
    client = BingXClient(cfg)
    client.session = FakeSession([
        {"code": 109429, "msg": "Too many requests"},
        {"code": 0, "data": {"ok": True}},
    ])

    assert client.public_get("/path") == {"ok": True}
    assert client.session.calls == 2
    assert sleeps == [3]


def test_public_get_stops_after_rate_limit_retries(monkeypatch):
    monkeypatch.setattr("trading_bot.bingx.client.time.sleep", lambda seconds: None)
    cfg = BotConfig(
        bingx_min_request_interval_sec=0,
        bingx_rate_limit_sleep_sec=1,
        bingx_max_retries=0,
    )
    client = BingXClient(cfg)
    client.session = FakeSession([{ "code": 109429, "msg": "Too many requests" }])

    try:
        client.public_get("/path")
    except BingXError as exc:
        assert "109429" in str(exc)
    else:
        raise AssertionError("expected BingXError")
