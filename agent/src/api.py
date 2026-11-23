"""FastAPI backend for the reservation voice agent.

Run from the ``agent`` directory with either:

    uvicorn src.api:app --reload
    uvicorn api:app --app-dir src --reload
"""

from __future__ import annotations

import logging
import os
import secrets
import sqlite3
from contextlib import closing
from datetime import timedelta
from typing import Annotated, Any
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from livekit import api as livekit_api
from pydantic import BaseModel, Field

try:  # package import: uvicorn src.api:app
    from .booking_store import (
        create_crm_ticket,
        create_reservation,
        init_db,
        list_crm_tickets,
        list_reservations,
        open_db,
        slot_status,
    )
    from .config import ApiConfig
    from .rate_limit_store import SqliteRateLimiter
    from .session_auth import SessionManager
except ImportError:  # script import: uvicorn api:app --app-dir src
    from booking_store import (  # type: ignore[no-redef]
        create_crm_ticket,
        create_reservation,
        init_db,
        list_crm_tickets,
        list_reservations,
        open_db,
        slot_status,
    )
    from config import ApiConfig  # type: ignore[no-redef]
    from rate_limit_store import SqliteRateLimiter  # type: ignore[no-redef]
    from session_auth import SessionManager  # type: ignore[no-redef]

load_dotenv(".env.local")
load_dotenv()

logger = logging.getLogger("api")

VALIDATION_CODES = {
    "name_required",
    "name_too_long",
    "invalid_date",
    "invalid_time",
    "not_offered",
    "past",
}


class ReservationRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    time: str = Field(pattern=r"^\d{2}:\d{2}$")
    session_id: str | None = Field(default=None, max_length=200)


class CrmTicketRequest(BaseModel):
    idempotency_key: str = Field(min_length=1, max_length=300)
    session_id: str = Field(min_length=1, max_length=300)
    event: str = Field(default="call.completed", max_length=100)
    summary: str = Field(min_length=1, max_length=2000)
    payload: dict[str, Any] = Field(default_factory=dict)
    source: str = Field(default="agent", max_length=50)


class SessionLoginRequest(BaseModel):
    passphrase: str = Field(min_length=1, max_length=300)


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _limiter(request: Request, bucket: str) -> SqliteRateLimiter:
    return getattr(request.app.state, f"{bucket}_limiter")


def _limit_token(request: Request) -> None:
    _limiter(request, "token").check(_client_key(request))


def _limit_booking(request: Request) -> None:
    _limiter(request, "booking").check(_client_key(request))


def _limit_crm(request: Request) -> None:
    _limiter(request, "crm").check(_client_key(request))


def get_config(request: Request) -> ApiConfig:
    return request.app.state.config


def get_session_manager(request: Request) -> SessionManager:
    return request.app.state.session_manager


def require_session(
    request: Request,
    config: Annotated[ApiConfig, Depends(get_config)],
    manager: Annotated[SessionManager, Depends(get_session_manager)],
) -> None:
    if not config.demo_passphrase:
        return
    if not manager.verify(request.cookies.get(manager.cookie_name)):
        raise HTTPException(status_code=401, detail="Sign in to start a call.")


def require_webhook_secret(
    config: Annotated[ApiConfig, Depends(get_config)],
    x_webhook_secret: Annotated[str | None, Header()] = None,
) -> None:
    if not config.webhook_secret:
        return
    if not x_webhook_secret or not secrets.compare_digest(
        x_webhook_secret, config.webhook_secret
    ):
        raise HTTPException(status_code=401, detail="Invalid webhook secret.")


def create_app() -> FastAPI:
    config = ApiConfig.from_env()
    init_db(config.reservations_db_path)

    app = FastAPI(
        title="Project 25 - Reservation API",
        version="2.0.0",
        description=(
            "Backend for the LiveKit appointment voice agent. "
            "Provides availability, reservations, LiveKit tokens, and CRM "
            "tickets for post-call automation."
        ),
    )
    app.state.config = config
    app.state.session_manager = SessionManager(
        secret=config.session_secret,
        ttl_seconds=config.session_ttl_seconds,
        cookie_secure=config.session_cookie_secure,
    )
    for bucket, limit in (
        ("token", config.token_rate_limit),
        ("booking", config.booking_rate_limit),
        ("crm", config.crm_rate_limit),
    ):
        setattr(
            app.state,
            f"{bucket}_limiter",
            SqliteRateLimiter(
                config.rate_limit_db_path,
                bucket,
                limit,
                config.rate_limit_window_seconds,
            ),
        )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(config.allowed_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        location = ".".join(
            str(part) for part in first.get("loc", ()) if part != "body"
        )
        message = str(first.get("msg", "Invalid request."))
        detail = f"{location}: {message}" if location else message
        return JSONResponse(
            status_code=400,
            content={"detail": detail, "code": "validation_error"},
        )

    @app.exception_handler(sqlite3.Error)
    async def database_exception_handler(
        request: Request, exc: sqlite3.Error
    ) -> JSONResponse:
        logger.exception("Database error")
        return JSONResponse(
            status_code=503,
            content={
                "detail": "The reservation database is unavailable.",
                "code": "database_unavailable",
            },
        )

    @app.get("/")
    def home() -> dict[str, str]:
        return {
            "message": "Project 25 API is running",
            "version": app.version,
            "docs": "/docs",
        }

    @app.get("/health")
    def health(
        config: Annotated[ApiConfig, Depends(get_config)],
    ) -> dict[str, str]:
        with closing(open_db(config.reservations_db_path)) as db:
            db.execute("SELECT 1").fetchone()
        return {
            "status": "ok",
            "database": "ok",
            "timezone": "Africa/Tunis",
            "version": app.version,
        }

    @app.get("/availability")
    def get_availability(
        date: str,
        time: str,
        config: Annotated[ApiConfig, Depends(get_config)],
    ) -> dict[str, Any]:
        status = slot_status(date, time, config.reservations_db_path)
        if not status.valid:
            raise HTTPException(
                status_code=400,
                detail=status.message,
            )
        return {
            "result": status.message,
            "available": status.available,
            "valid": status.valid,
            "code": status.code,
        }

    @app.get("/reservations")
    def get_reservations(
        config: Annotated[ApiConfig, Depends(get_config)],
        session_id: str | None = None,
    ) -> list[dict[str, Any]]:
        return list_reservations(session_id, config.reservations_db_path)

    @app.post(
        "/reservations",
        status_code=201,
        dependencies=[Depends(_limit_booking)],
    )
    def add_reservation(
        reservation: ReservationRequest,
        config: Annotated[ApiConfig, Depends(get_config)],
    ) -> dict[str, Any]:
        outcome = create_reservation(
            reservation.name,
            reservation.date,
            reservation.time,
            session_id=reservation.session_id,
            path=config.reservations_db_path,
        )

        if outcome.code == "duplicate":
            raise HTTPException(status_code=409, detail=outcome.message)
        if outcome.code in VALIDATION_CODES:
            raise HTTPException(status_code=400, detail=outcome.message)
        if not outcome.ok:
            raise HTTPException(status_code=500, detail=outcome.message)

        return {
            "message": outcome.message,
            "reservation": {
                "id": outcome.reservation_id,
                "name": " ".join(reservation.name.split()),
                "date": reservation.date,
                "time": reservation.time,
                "session_id": reservation.session_id,
                "created_at": outcome.created_at,
            },
        }

    @app.get(
        "/crm/tickets",
        dependencies=[Depends(_limit_crm), Depends(require_webhook_secret)],
    )
    def get_crm_tickets(
        config: Annotated[ApiConfig, Depends(get_config)],
        limit: Annotated[int, Query(ge=1, le=500)] = 50,
    ) -> list[dict[str, Any]]:
        return list_crm_tickets(limit, config.reservations_db_path)

    @app.post(
        "/crm/tickets",
        status_code=201,
        dependencies=[Depends(_limit_crm), Depends(require_webhook_secret)],
    )
    def add_crm_ticket(
        ticket: CrmTicketRequest,
        config: Annotated[ApiConfig, Depends(get_config)],
    ) -> JSONResponse:
        created, record = create_crm_ticket(
            ticket.model_dump(),
            config.reservations_db_path,
        )
        return JSONResponse(
            status_code=201 if created else 200,
            content={"created": created, "ticket": record},
        )

    @app.get("/session")
    def session_status(
        request: Request,
        config: Annotated[ApiConfig, Depends(get_config)],
        manager: Annotated[SessionManager, Depends(get_session_manager)],
    ) -> dict[str, bool]:
        required = bool(config.demo_passphrase)
        return {
            "auth_required": required,
            "authenticated": not required
            or manager.verify(request.cookies.get(manager.cookie_name)),
        }

    @app.post("/session", dependencies=[Depends(_limit_token)])
    def create_session(
        body: SessionLoginRequest,
        response: Response,
        config: Annotated[ApiConfig, Depends(get_config)],
        manager: Annotated[SessionManager, Depends(get_session_manager)],
    ) -> dict[str, Any]:
        if not config.demo_passphrase:
            raise HTTPException(
                status_code=503,
                detail="Demo authentication is not configured.",
            )
        if not secrets.compare_digest(body.passphrase, config.demo_passphrase):
            raise HTTPException(status_code=401, detail="Invalid passphrase.")
        response.set_cookie(
            manager.cookie_name,
            manager.issue(),
            max_age=config.session_ttl_seconds,
            httponly=True,
            samesite="strict",
            secure=manager.cookie_secure,
            path="/",
        )
        return {"ok": True, "expires_in": config.session_ttl_seconds}

    @app.post("/logout")
    def delete_session(
        response: Response,
        manager: Annotated[SessionManager, Depends(get_session_manager)],
    ) -> dict[str, bool]:
        response.delete_cookie(manager.cookie_name, path="/")
        return {"ok": True}

    @app.post(
        "/token",
        status_code=201,
        dependencies=[Depends(_limit_token), Depends(require_session)],
    )
    def create_livekit_token(
        config: Annotated[ApiConfig, Depends(get_config)],
    ) -> dict[str, Any]:
        api_key = os.getenv("LIVEKIT_API_KEY")
        api_secret = os.getenv("LIVEKIT_API_SECRET")
        server_url = os.getenv("LIVEKIT_URL")

        if not all([api_key, api_secret, server_url]):
            raise HTTPException(
                status_code=500,
                detail="LiveKit server configuration is missing.",
            )

        room_name = f"reservation-{uuid4().hex}"
        participant_id = f"user-{uuid4().hex}"

        token = (
            livekit_api.AccessToken(api_key, api_secret)
            .with_identity(participant_id)
            .with_name("Visitor")
            .with_ttl(timedelta(seconds=config.token_ttl_seconds))
            .with_grants(
                livekit_api.VideoGrants(
                    room_join=True,
                    room=room_name,
                    can_publish=True,
                    can_subscribe=True,
                )
            )
            .with_room_config(
                livekit_api.RoomConfiguration(
                    agents=[livekit_api.RoomAgentDispatch(agent_name="agent")]
                )
            )
            .to_jwt()
        )

        return {
            "server_url": server_url,
            "participant_token": token,
            "room_name": room_name,
            "participant_identity": participant_id,
        }

    return app


app = create_app()
