from typing import Optional

from pydantic import BaseModel, Field


class Odds(BaseModel):
    home: float = Field(..., gt=1, examples=[1.9])
    draw: float = Field(..., gt=1, examples=[3.6])
    away: float = Field(..., gt=1, examples=[4.2])


class MatchInput(BaseModel):
    home_team: str = Field(..., examples=["Arsenal"])
    away_team: str = Field(..., examples=["Chelsea"])
    match_date: Optional[str] = Field(None, description="YYYY-MM-DD, defaults to today", examples=["2026-12-05"])
    odds: Optional[Odds] = Field(None, description="Decimal bookmaker odds, enables value analysis")
    llm: bool = Field(False, description="Also return a Claude briefing (needs ANTHROPIC_API_KEY)")
