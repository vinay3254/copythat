"""Runtime settings, loaded from the environment and .env."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv(override=True)  # project .env wins over stale shell exports
except ImportError:  # dotenv is optional
    pass


@dataclass
class Settings:
    api_key: str = field(default_factory=lambda: os.getenv("OPENROUTER_API_KEY", ""), repr=False)
    base_url: str = "https://openrouter.ai/api"
    jev_model: str = field(default_factory=lambda: os.getenv("JEV_MODEL", "typesafe/jev-1.13"))
    answer_model: str = field(
        default_factory=lambda: os.getenv("ANSWER_MODEL", "google/gemini-3.8-flash")
    )
    # The answer writer can use any OpenAI-compatible endpoint (OpenRouter by
    # default, or a local OmniRoute router); Jev always goes through OpenRouter.
    llm_base_url: str = field(
        default_factory=lambda: os.getenv("LLM_BASE_URL", "https://openrouter.ai/api")
    )
    # model that reads uploaded images (must accept image input); explicit, because auto-routing may pick a text-only provider
    # largest prompt the long-context mode may send (the answer model's context window, with headroom)
    long_context_max_tokens: int = field(default_factory=lambda: int(os.getenv("LONG_CONTEXT_MAX_TOKENS", "900000")))
    vision_model: str = field(default_factory=lambda: os.getenv("VISION_MODEL", "agy/gemini-3.5-flash-lite"))
    llm_api_key: str = field(default_factory=lambda: os.getenv("LLM_API_KEY", ""), repr=False)
    # USD per million tokens, used only when the endpoint omits cost.
    llm_price_in: float = field(default_factory=lambda: float(os.getenv("LLM_PRICE_IN", "0.30")))
    llm_price_out: float = field(default_factory=lambda: float(os.getenv("LLM_PRICE_OUT", "2.50")))
    answer_max_tokens: int = 400
    budget: int = field(default_factory=lambda: int(os.getenv("RETRIEVAL_BUDGET", "6")))
    # budget unit is an assumption until organizers confirm: calls | tokens | both
    budget_unit: str = field(default_factory=lambda: os.getenv("BUDGET_UNIT", "calls"))
    token_limit: int | None = None

    dataset: str = field(default_factory=lambda: os.getenv("CSE_DATASET", "company" if Path("data/company.db").exists() else "mock"))

    def __post_init__(self):
        if self.dataset not in ("mock", "company", "company_large", "kafka"):
            raise ValueError("CSE_DATASET must be mock, company, company_large or kafka")

    # retrieval
    top_k: int = 4
    source_floor: float = 0.15  # skip sources with P(useful) below this

    # decisions
    ambiguity_threshold: float = 0.9  # clarify before retrieval only when very sure
    underspecified_threshold: float = 0.6  # tuned on practice set: Atlas 0.64, others <= 0.21
    min_sources_before_stop: int = 2  # confirm with the next useful source before stopping
    sufficiency_threshold: float = 0.6
    accept_threshold: float = 0.35  # evidence p_support needed to count as accepted
    conflict_top_n: int = 4
    conflict_margin: float = 0.15  # p_support gap needed to settle a contradiction

    # freshness
    half_life_days: float = 180.0
    supersede_penalty: float = 0.3

    trace_dir: Path = Path("traces")
    report_dir: Path = field(default_factory=lambda: Path(os.getenv("CSE_REPORT_DIR", "reports")))
    # Authentication / OAuth
    google_client_id: str = field(default_factory=lambda: os.getenv("GOOGLE_CLIENT_ID", ""), repr=False)
    google_client_secret: str = field(default_factory=lambda: os.getenv("GOOGLE_CLIENT_SECRET", ""), repr=False)
    github_client_id: str = field(default_factory=lambda: os.getenv("GITHUB_CLIENT_ID", ""), repr=False)
    github_client_secret: str = field(default_factory=lambda: os.getenv("GITHUB_CLIENT_SECRET", ""), repr=False)
    auth_required: bool = field(default_factory=lambda: ("PYTEST_CURRENT_TEST" not in os.environ and os.getenv("AUTH_REQUIRED", "1").lower() not in ("0", "false", "no")))


    @property
    def llm_key(self) -> str:
        return self.llm_api_key or self.api_key

    @property
    def api_keys(self) -> list[str]:
        """Primary OpenRouter key, then fallbacks (OPENROUTER_FALLBACK_KEYS, comma-separated)."""
        extra = os.getenv("OPENROUTER_FALLBACK_KEYS", "").split(",")
        return list(dict.fromkeys(k.strip() for k in [self.api_key, *extra] if k.strip()))


def load() -> Settings:
    return Settings()
