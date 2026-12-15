"""FastAPI application factory and challenge endpoints."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from vera.clock import SimulatedClock
from vera.config import Settings
from vera.decision import DecisionEngine
from vera.llm import LanguageComposer, build_provider
from vera.replies import ReplyEngine
from vera.schemas import (
    ContextAcknowledgement,
    ContextRequest,
    HealthResponse,
    MetadataResponse,
    ReplyRequest,
    ReplyResponse,
    TeardownResponse,
    TickRequest,
    TickResponse,
)
from vera.state import SQLiteState
from vera.teardown import clear_test_state


LOGGER = logging.getLogger("vera")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def create_app(
    settings: Settings | None = None,
    state: SQLiteState | None = None,
) -> FastAPI:
    service_settings = settings or Settings()
    store = state or SQLiteState(service_settings.database_path)
    clock = SimulatedClock(store)
    provider, provider_status = build_provider(service_settings)
    language_composer = LanguageComposer(provider, provider_status=provider_status)
    decision_engine = DecisionEngine(
        store,
        language_composer=language_composer,
        max_llm_calls_per_tick=service_settings.llm_max_calls_per_tick,
    )
    reply_engine = ReplyEngine(store)
    started = time.monotonic()

    app = FastAPI(title="magicpin VERA Challenge Bot", version=service_settings.version)
    app.state.settings = service_settings
    app.state.store = store
    app.state.clock = clock
    app.state.decision_engine = decision_engine
    app.state.reply_engine = reply_engine
    app.state.language_composer = language_composer

    @app.middleware("http")
    async def context_size_limit(request: Request, call_next):
        if request.method == "POST" and request.url.path == "/v1/context":
            raw_length = request.headers.get("content-length")
            if raw_length is not None:
                try:
                    if int(raw_length) > service_settings.max_context_bytes:
                        return JSONResponse(
                            status_code=413,
                            content={
                                "accepted": False,
                                "reason": "payload_too_large",
                            },
                        )
                except ValueError:
                    return JSONResponse(
                        status_code=400,
                        content={
                            "accepted": False,
                            "reason": "invalid_content_length",
                        },
                    )
            else:
                body = await request.body()
                if len(body) > service_settings.max_context_bytes:
                    return JSONResponse(
                        status_code=413,
                        content={
                            "accepted": False,
                            "reason": "payload_too_large",
                        },
                    )
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        if request.url.path == "/v1/context":
            return JSONResponse(
                status_code=400,
                content={
                    "accepted": False,
                    "reason": "malformed_request",
                    "details": exc.errors(),
                },
            )
        return JSONResponse(
            status_code=422,
            content={"detail": exc.errors()},
        )

    @app.get("/v1/healthz", response_model=HealthResponse)
    def healthz() -> HealthResponse:
        return HealthResponse(
            status="ok",
            uptime_seconds=int(time.monotonic() - started),
            contexts_loaded=store.context_counts(),
        )

    @app.get("/v1/metadata", response_model=MetadataResponse)
    def metadata() -> MetadataResponse:
        return MetadataResponse(
            team_name=service_settings.team_name,
            team_members=service_settings.team_members,
            model=service_settings.model,
            approach=service_settings.approach,
            contact_email=service_settings.contact_email,
            version=service_settings.version,
            submitted_at=service_settings.submitted_at,
        )

    @app.post(
        "/v1/context",
        response_model=ContextAcknowledgement,
        response_model_exclude_none=True,
    )
    def push_context(body: ContextRequest):
        stored_at = utc_now_iso()
        result = store.upsert_context(
            scope=body.scope.value,
            context_id=body.context_id,
            version=body.version,
            payload=body.payload,
            delivered_at=body.delivered_at.isoformat(),
            stored_at=stored_at,
        )
        if not result.accepted:
            response = ContextAcknowledgement(
                accepted=False,
                reason="stale_version",
                current_version=result.current_version,
            )
            return JSONResponse(
                status_code=409,
                content=response.model_dump(exclude_none=True),
            )

        return ContextAcknowledgement(
            accepted=True,
            ack_id=f"ack_{body.context_id}_v{body.version}",
            stored_at=result.stored_at,
        )

    @app.post(
        "/v1/tick",
        response_model=TickResponse,
        response_model_exclude_none=True,
    )
    def tick(body: TickRequest) -> TickResponse:
        observed_now = clock.observe(body.now)
        return TickResponse(
            actions=decision_engine.decide(body.available_triggers, observed_now)
        )

    @app.post(
        "/v1/reply",
        response_model=ReplyResponse,
        response_model_exclude_none=True,
    )
    def reply(body: ReplyRequest) -> ReplyResponse:
        observed_at = clock.observe(body.received_at)
        return reply_engine.handle(body, observed_at)

    @app.post("/v1/teardown", response_model=TeardownResponse)
    def teardown() -> TeardownResponse:
        clear_test_state(store)
        LOGGER.info("Challenge state cleared")
        return TeardownResponse(status="ok", cleared=True)

    return app
