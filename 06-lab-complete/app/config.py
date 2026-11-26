import os
from dataclasses import dataclass
from decimal import Decimal

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    port: int
    environment: str
    agent_api_key: str
    redis_url: str
    rate_limit_per_minute: int
    monthly_budget_usd: Decimal
    log_level: str


settings = Settings(
    port=int(os.getenv("PORT", "8000")),
    environment=os.getenv("ENVIRONMENT", "development"),
    agent_api_key=os.getenv("AGENT_API_KEY", ""),
    redis_url=os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0"),
    rate_limit_per_minute=int(os.getenv("RATE_LIMIT_PER_MINUTE", "10")),
    monthly_budget_usd=Decimal(os.getenv("MONTHLY_BUDGET_USD", "10")),
    log_level=os.getenv("LOG_LEVEL", "INFO"),
)
if settings.rate_limit_per_minute < 1 or not settings.monthly_budget_usd.is_finite() or settings.monthly_budget_usd < 0:
    raise ValueError("Invalid rate limit or monthly budget")
