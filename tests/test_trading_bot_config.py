from trading_bot.config import BotConfig


def test_static_symbol_lists_removed():
    cfg = BotConfig()
    assert not hasattr(cfg, "primary_symbols")
    assert not hasattr(cfg, "secondary_symbols")
    assert not hasattr(cfg, "avoid_symbols")
    assert not hasattr(cfg, "symbols")


def test_demo_base_url_forces_vst():
    cfg = BotConfig(trading_env="demo", bingx_demo_base_url="https://open-api.bingx.com")
    assert cfg.base_url == "https://open-api-vst.bingx.com"
