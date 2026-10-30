"""Runtime settings, loaded from the environment and .env."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # dotenv is optional
    pass


@dataclass
class Settings:
    api_key: str = field(default_factory=lambda: os.getenv("OPENROUTER_API_KEY", ""))
    base_url: str = "https://openrouter.ai/api"
    jev_model: str = field(default_factory=lambda: os.getenv("JEV_MODEL", "typesafe/jev-1.13"))
    answer_model: str = field(
        default_factory=lambda: os.getenv("ANSWER_MODEL", "google/gemini-3.8-flash")
    )
    answer_max_tokens: int = 400
    budget: int = field(default_factory=lambda: int(os.getenv("RETRIEVAL_BUDGET", "6")))
    # budget unit is an assumption until organizers confirm: calls | tokens | both
    budget_unit: str = field(default_factory=lambda: os.getenv("BUDGET_UNIT", "calls"))
    token_limit: int | None = None

    # retrieval
    top_k: int = 4
    source_floor: float = 0.15  # skip sources with P(useful) below this

    # decisions
    ambiguity_threshold: float = 0.7
    sufficiency_threshold: float = 0.6
    accept_threshold: float = 0.35  # evidence p_support needed to count as accepted
    conflict_top_n: int = 4
    conflict_margin: float = 0.15  # p_support gap needed to settle a contradiction

    # freshness
    half_life_days: float = 180.0
    supersede_penalty: float = 0.3

    trace_dir: Path = Path("traces")
    report_dir: Path = Path("reports")


def load() -> Settings:
    return Settings()
