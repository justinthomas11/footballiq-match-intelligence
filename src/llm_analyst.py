"""
src/llm_analyst.py — Claude pre-match briefing
===============================================
Sends the grounding block from src/rag_context.py to Claude and gets back a
schema-validated briefing (structured outputs). The probabilities are the model's;
Claude explains them and never changes them.

Model is configurable with FOOTBALLIQ_LLM_MODEL (default claude-opus-5-5).
Never raises: on any failure it returns {"error": "..."} so the app still renders.
"""

from __future__ import annotations

import logging
import os

from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()
logger = logging.getLogger(__name__)

MODEL = os.getenv("FOOTBALLIQ_LLM_MODEL", "claude-opus-5-5")

SYSTEM_PROMPT = """You are a football analyst writing a short pre-match briefing for a
betting-literate reader. You are given the only facts you may use: model probabilities,
expected goals, Elo ratings, recent results, head-to-head and (sometimes) bookmaker odds.

Explain what drives the model's numbers and where it could be wrong. Do not invent
injuries, line-ups, transfers, managers or any fact not in the context. Do not restate
probabilities as different numbers. If the context carries data warnings, mention them.
If bookmaker odds are present, say whether the model sees value and remind the reader
that the model loses to the market on average (it does in backtests)."""


class Briefing(BaseModel):
    headline: str = Field(description="One-line take on the match, under 15 words")
    summary: str = Field(description="2-3 sentences explaining the model's view")
    key_factors: list[str] = Field(description="2-4 data-backed reasons, each one sentence")
    risk_flags: list[str] = Field(description="1-3 ways the prediction could be wrong")
    market_angle: str = Field(description="One sentence on goals/BTTS/value markets from the given numbers")


_client = None


def _get_client():
    global _client
    if _client is None:
        import anthropic
        _client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY (or an `ant auth login` profile)
    return _client


def analyse(rag_context: str, model: str = MODEL) -> dict:
    try:
        import anthropic
    except ImportError:
        return {"error": "anthropic package not installed (pip install anthropic)"}
    try:
        response = _get_client().beta.messages.parse(
            model=model,
            max_tokens=4000,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": rag_context}],
            output_format=Briefing,
            output_config={"effort": "low"},  # short, fully grounded task
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",  # on a policy decline, retry on a fallback model in the same call
        )
        if response.stop_reason == "refusal":
            return {"error": "The model declined to write this briefing."}
        if response.parsed_output is None:
            return {"error": f"No briefing returned (stop reason: {response.stop_reason})."}
        return {**response.parsed_output.model_dump(), "model": response.model}
    except anthropic.AuthenticationError:
        return {"error": "No valid ANTHROPIC_API_KEY. Add it to .env to enable AI briefings."}
    except anthropic.RateLimitError:
        return {"error": "Claude rate limit reached; try again in a minute."}
    except anthropic.APIConnectionError:
        return {"error": "Could not reach the Claude API."}
    except anthropic.APIStatusError as exc:
        logger.warning(f"Claude API error {exc.status_code}: {exc.message}")
        return {"error": f"Claude API error {exc.status_code}."}
    except Exception as exc:  # the app must render even if the briefing fails
        logger.warning(f"briefing failed: {exc}")
        return {"error": f"Briefing unavailable: {str(exc)[:200]}"}


def available() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))
