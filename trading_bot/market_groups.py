from __future__ import annotations

import re

GROUP_ORDER = [
    "crypto_major",
    "crypto_alt",
    "precious_metals",
    "industrial_metals",
    "energy",
    "soft_commodities",
    "forex_major",
    "forex_cross",
    "forex_exotic_dxy",
    "us_indices_etfs",
    "country_sector_etfs",
    "mega_cap_stocks",
    "banks_financials",
    "healthcare_industrial",
    "energy_stocks",
    "semis_ai_infra",
    "spec_growth_private",
]

GROUP_LABELS = {
    "crypto_major": "Crypto Majors",
    "crypto_alt": "Crypto Alts / High Beta",
    "precious_metals": "Precious Metals",
    "industrial_metals": "Industrial Metals",
    "energy": "Energy",
    "soft_commodities": "Soft Commodities",
    "forex_major": "Forex Majors",
    "forex_cross": "Forex Crosses",
    "forex_exotic_dxy": "Forex Exotics / DXY",
    "us_indices_etfs": "US Indices / ETFs",
    "country_sector_etfs": "Country / Sector ETFs",
    "mega_cap_stocks": "Mega Cap Stocks",
    "banks_financials": "Banks / Financials",
    "healthcare_industrial": "Healthcare / Industrial",
    "energy_stocks": "Energy Stocks",
    "semis_ai_infra": "Semis / AI Infra",
    "spec_growth_private": "Spec Growth / Private",
    "unknown": "Unknown",
}

CRYPTO_MAJOR = {"BTC", "ETH", "BNB", "SOL", "XRP", "ADA", "DOGE", "TRX", "LTC", "BCH", "ETC", "LINK", "DOT", "AVAX", "NEAR", "XLM", "TON", "TONCOIN"}
FOREX_MAJOR = {"NCFXEUR2USD", "NCFXUSD2JPY", "NCFXAUD2USD", "NCFXUSD2CAD", "NCFXUSD2CHF", "NCFXGBP2USD", "NCFXNZD2USD"}
FOREX_CROSS = {"NCFXGBP2JPY", "NCFXEUR2JPY", "NCFXEUR2GBP", "NCFXEUR2CHF", "NCFXGBP2CHF", "NCFXAUD2JPY", "NCFXCAD2JPY", "NCFXEUR2CAD", "NCFXEURSGD2USD", "NCFXNZD2JPY"}
FOREX_EXOTIC_DXY = {"NCFXUSD2TRY", "NCFXUSD2DKK", "NCFXUSD2NOK", "NCFXUSD2SEK", "NCSIDXY2USD"}
US_INDICES_ETFS = {"NCSKSPY2USD", "NCSKQQQ2USD", "NCSIDOWJONES2USD", "NCSINASDAQ1002USD", "NCSISP5002USD"}
COUNTRY_SECTOR_ETFS = {"NCSIEWY2USD", "NCSIEWJ2USD", "NCSIFLKR2USD", "NCSKXLE2USD", "NCSKXOP2USD", "NCSKSOXL2USD", "NCSKBDRY2USD", "NCSKBWET2USD"}
MEGA_CAP_STOCKS = {"NCSKMSFT2USD", "NCSKGOOGL2USD", "NCSKAMZN2USD", "NCSKTSLA2USD", "NCSKARM2USD", "NCSKINTC2USD", "NCSKAAPL2USD", "NCSKCOIN2USD", "NCSKNVDA2USD", "NCSKMETA2USD", "NCSKMSTR2USD", "NCSKHOOD2USD", "NCSKPLTR2USD", "NCSKCSCO2USD", "NCSKACN2USD", "NCSKASML2USD", "NCSKORCL2USD", "NCSKIBM2USD", "NCSKGME2USD", "NCSKGE2USD", "NCSKMCD2USD", "NCSKNETFLIX2USD"}
BANKS_FINANCIALS = {"NCSKJPM2USD", "NCSKMS2USD", "NCSKGS2USD"}
HEALTHCARE_INDUSTRIAL = {"NCSKJNJ2USD", "NCSKLMT2USD", "NCSKRKLB2USD", "NCSKGE2USD"}
ENERGY_STOCKS = {"NCSKCOP2USD", "NCSKXOM2USD", "NCSKOXY2USD", "NCSKLNG2USD", "NCSKSLB2USD"}
SEMIS_AI_INFRA = {"NCSKAMD2USD", "NCSKAVGO2USD", "NCSKCOHR2USD", "NCSKAMAT2USD", "NCSKLRCX2USD", "NCSKSMCI2USD", "NCSKLITE2USD", "STX", "NCSKWDC2USD", "NCSKSKHYNIX2USD", "NCSKSAMSUNG2USD", "NCSKDRAM2USD", "NCSKSNDK2USD", "NCSKAAOI2USD", "NCSKMRVL2USD", "NCSKCRDO2USD", "NCSKAXTI2USD"}
SPEC_GROWTH_PRIVATE = {"NCSKIONQ2USD", "SIREN", "NCSKOPENAIV2USD", "NCSKANTHROPIC2USD", "NCSKUSAR2USD", "NCSKCBRS2USD", "NCSIKOSPI2USD", "NCSKAPP2USD", "NCSKRDDT2USD", "NCSKCRCL2USD", "NCSKVCX2USD", "NCSKNBIS2USD", "NCSKLWLG2USD", "NCSKKOPN2USD", "NCSKASTS2USD"}

def _base(symbol: str) -> str:
    raw = str(symbol).upper().replace("-USDT", "")
    return re.sub(r"[^A-Z0-9]+", "", raw)

def market_group(symbol: str) -> str:
    base = _base(symbol)
    if base in CRYPTO_MAJOR:
        return "crypto_major"
    if base in FOREX_MAJOR:
        return "forex_major"
    if base in FOREX_CROSS:
        return "forex_cross"
    if base in FOREX_EXOTIC_DXY:
        return "forex_exotic_dxy"
    if base in US_INDICES_ETFS:
        return "us_indices_etfs"
    if base in COUNTRY_SECTOR_ETFS:
        return "country_sector_etfs"
    if base in BANKS_FINANCIALS:
        return "banks_financials"
    if base in ENERGY_STOCKS:
        return "energy_stocks"
    if base in SEMIS_AI_INFRA:
        return "semis_ai_infra"
    if base in SPEC_GROWTH_PRIVATE:
        return "spec_growth_private"
    if base in HEALTHCARE_INDUSTRIAL:
        return "healthcare_industrial"
    if base in MEGA_CAP_STOCKS:
        return "mega_cap_stocks"
    if "XAU" in base or "PAXG" in base or "XAG" in base or "SILVER" in base or "PLATINUM" in base or "PALLADIUM" in base:
        return "precious_metals"
    if "COPPER" in base or "NICKEL" in base or "ZINC" in base or "ALUMINIUM" in base or "LEAD" in base:
        return "industrial_metals"
    if "NATURALGAS" in base or "GASOLINE" in base or "HEATINGOIL" in base or "OILWTI" in base or "OILBRENT" in base:
        return "energy"
    if "COFFEE" in base or "COCOA" in base or "SOYBEANS" in base:
        return "soft_commodities"
    if base.startswith("NCSK") or base.startswith("NCSI"):
        return "spec_growth_private"
    return "crypto_alt"

def market_group_label(symbol: str) -> str:
    return GROUP_LABELS.get(market_group(symbol), GROUP_LABELS["unknown"])
