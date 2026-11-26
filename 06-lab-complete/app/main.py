import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from time import perf_counter
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field
from redis.exceptions import RedisError

from app.auth import verify_api_key
from app.config import settings
from app.cost_guard import check_budget, record_cost
from app.rate_limiter import check_rate_limit
from app.redis_client import r, redis_healthy
from utils.mock_llm import MOCK_RESPONSES, ask as llm_ask

MAX_OUTPUT_TOKENS = max(len(text.split()) for answers in MOCK_RESPONSES.values() for text in answers)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps({
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "lvl": record.levelname,
            **record.msg,
        })


logger = logging.getLogger(__name__)
logger.setLevel(settings.log_level)
handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())
logger.addHandler(handler)
logger.propagate = False


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info({"event": "startup", "environment": settings.environment})
    try:
        yield
    finally:
        r.close()
        logger.info({"event": "shutdown"})


app = FastAPI(title="Production AI Agent", lifespan=lifespan)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)


@app.middleware("http")
async def log_request(request: Request, call_next):
    start = perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = request.scope.get("route")
        logger.info({
            "event": "request", "method": request.method,
            "path": route.path if route else None, "status": status,
            "ms": round((perf_counter() - start) * 1000, 2),
        })


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def readiness():
    if not redis_healthy():
        raise HTTPException(status_code=503, detail="Redis unavailable")
    return {"ready": True}


@app.post("/ask")
def ask(body: AskRequest, key: Annotated[str, Depends(verify_api_key)]):
    input_tokens = len(body.question.split())
    try:
        check_rate_limit(key)
        reservation = check_budget(input_tokens, MAX_OUTPUT_TOKENS)
        try:
            answer = llm_ask(body.question)
        except Exception:
            record_cost(reservation, 0, 0)
            raise
        record_cost(reservation, input_tokens, len(answer.split()))
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="Redis unavailable") from exc
    return {"question": body.question, "answer": answer}
