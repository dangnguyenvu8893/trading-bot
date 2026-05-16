from trading_bot.config import BotConfig


def test_symbols_exclude_avoid():
    cfg = BotConfig()
    assert "BTC-USDT" in cfg.symbols
    assert "PEPE-USDT" not in cfg.symbols


def test_demo_base_url_forces_vst():
    cfg = BotConfig(trading_env="demo", bingx_demo_base_url="https://open-api.bingx.com")
    assert cfg.base_url == "https://open-api-vst.bingx.com"
