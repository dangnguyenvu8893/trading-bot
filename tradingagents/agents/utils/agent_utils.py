from langchain_core.messages import HumanMessage, RemoveMessage

# Import tools from separate utility files
from tradingagents.agents.utils.core_stock_tools import (
    get_stock_data
)
from tradingagents.agents.utils.technical_indicators_tools import (
    get_indicators
)
from tradingagents.agents.utils.fundamental_data_tools import (
    get_fundamentals,
    get_balance_sheet,
    get_cashflow,
    get_income_statement
)
from tradingagents.agents.utils.news_data_tools import (
    get_news,
    get_insider_transactions,
    get_global_news
)
from tradingagents.agents.utils.crypto_data_tools import (
    get_crypto_fundamentals,
    get_crypto_onchain_metrics,
    get_crypto_social_sentiment,
    get_crypto_dev_activity,
)
from tradingagents.agents.utils.github_tools import get_github_repo_activity
from tradingagents.agents.utils.macro_tools import get_macro_indicators


def get_language_instruction() -> str:
    """Return a prompt instruction for the configured output language.

    Returns empty string when English (default), so no extra tokens are used.
    Applied to every agent whose output reaches the saved report —
    analysts, researchers, debaters, research manager, trader, and
    portfolio manager — so a non-English run produces a fully localized
    report rather than a mix of languages.
    """
    from tradingagents.dataflows.config import get_config
    lang = get_config().get("output_language", "English")
    if lang.strip().lower() == "english":
        return ""
    return f" Write your entire response in {lang}."


def build_instrument_context(ticker: str) -> str:
    """Describe the exact instrument so agents preserve exchange-qualified tickers."""
    normalized = ticker.upper()
    if "-" in normalized and normalized.endswith(("-USDT", "-USDC", "-USD")):
        return (
            f"The instrument to analyze is `{ticker}` on crypto perpetual futures. "
            "Use this exact exchange symbol in every tool call, report, and recommendation. "
            "Treat the market as leveraged derivatives, not equity shares: focus on trend, "
            "volatility, liquidity, funding/mark-price risk when available, liquidation distance, "
            "position sizing, stop loss, take profit, and whether the setup is safe to execute on BingX Swap. "
            "Do not use equity fundamentals or insider-transaction logic for this symbol."
        )
    return (
        f"The instrument to analyze is `{ticker}`. "
        "Use this exact ticker in every tool call, report, and recommendation, "
        "preserving any exchange suffix (e.g. `.TO`, `.L`, `.HK`, `.T`)."
    )

def create_msg_delete():
    def delete_messages(state):
        """Clear messages and add placeholder for Anthropic compatibility"""
        messages = state["messages"]

        # Remove all messages
        removal_operations = [RemoveMessage(id=m.id) for m in messages]

        # Add a minimal placeholder message
        placeholder = HumanMessage(content="Continue")

        return {"messages": removal_operations + [placeholder]}

    return delete_messages


        
