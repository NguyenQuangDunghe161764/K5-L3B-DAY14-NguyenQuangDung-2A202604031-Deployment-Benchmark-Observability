from datetime import datetime, timezone

from fastapi import HTTPException

from app.config import settings
from app.redis_client import r

NANODOLLARS_PER_USD = 1_000_000_000
INPUT_COST_PER_TOKEN = 150
OUTPUT_COST_PER_TOKEN = 600

reserve_cost = r.register_script("""
local spent = tonumber(redis.call('GET', KEYS[1]) or '0')
if spent + tonumber(ARGV[1]) > tonumber(ARGV[2]) then
    return 0
end
redis.call('INCRBY', KEYS[1], ARGV[1])
redis.call('EXPIREAT', KEYS[1], ARGV[3])
return 1
""")

refund_cost = r.register_script("""
if redis.call('EXISTS', KEYS[1]) == 1 then
    redis.call('DECRBY', KEYS[1], ARGV[1])
end
""")


def check_budget(input_tokens: int, max_output_tokens: int) -> tuple[str, int]:
    """Reserve the maximum request cost atomically before invoking the model."""
    now = datetime.now(timezone.utc)
    next_month = now.replace(
        year=now.year + (now.month == 12),
        month=now.month % 12 + 1,
        day=1, hour=0, minute=0, second=0, microsecond=0,
    )
    key = f"day14:cost:{now:%Y-%m}"
    reserved = input_tokens * INPUT_COST_PER_TOKEN + max_output_tokens * OUTPUT_COST_PER_TOKEN
    limit = int(settings.monthly_budget_usd * NANODOLLARS_PER_USD)
    if not reserve_cost(keys=[key], args=[reserved, limit, int(next_month.timestamp())]):
        raise HTTPException(status_code=402, detail="Monthly budget exhausted")
    return key, reserved


def record_cost(reservation: tuple[str, int], input_tokens: int, output_tokens: int) -> float:
    key, reserved = reservation
    actual = input_tokens * INPUT_COST_PER_TOKEN + output_tokens * OUTPUT_COST_PER_TOKEN
    if actual < reserved:
        refund_cost(keys=[key], args=[reserved - actual])
    return actual / NANODOLLARS_PER_USD
