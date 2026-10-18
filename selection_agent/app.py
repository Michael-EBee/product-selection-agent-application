import hashlib
import hmac
import secrets
import sqlite3
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from argon2.exceptions import VerificationError
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from .admin import password_hasher
from .config import Settings
from .db import Database
from .models import LoginSession, ScopeGrant, User

COOKIE = "selection_session"
Scope = Literal["formal", "test"]


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class SessionView(BaseModel):
    username: str
    role: Literal["selector", "supervisor"]
    scope: Scope
    allowed_scopes: list[Scope]
    is_test_owner: bool
    effective_test_owner: bool
    permissions: list[str]
    csrf_token: str


class ScopeChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scope: Scope


class WorkspaceView(BaseModel):
    scope: Scope
    username: str
    permissions: list[str]
    effective_test_owner: bool


class ErrorView(BaseModel):
    code: str


def permissions(user: User, scope: str) -> list[str]:
    common = {"view", "ask"}
    selector = {"import", "analyze", "scenario", "submit", "withdraw_own"}
    supervisor = {"verify_source", "decide"}
    if user.is_test_owner and scope == "test":
        return sorted(common | selector | supervisor | {"self_review"})
    return sorted(common | (selector if user.role == "selector" else supervisor))


def token_hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def csrf_token(value: str) -> str:
    return hmac.new(value.encode(), b"selection-agent-csrf", hashlib.sha256).hexdigest()


def create_app(settings: Settings | None = None, clock=time.time):
    settings = settings or Settings.from_env()
    database = Database(settings)

    @asynccontextmanager
    async def lifespan(_):
        from .imports import recover_receivers
        from starlette.concurrency import run_in_threadpool
        await run_in_threadpool(recover_receivers, settings, database)
        from .ai_worker import recover_ai
        await run_in_threadpool(recover_ai,database)
        yield
        database.engine.dispose()

    app = FastAPI(title="Selection Agent", version="0.1.0", docs_url=None, redoc_url=None, lifespan=lifespan,
                  responses={status: {"model": ErrorView} for status in (401, 403, 404, 409, 422, 503)})
    app.state.database = database

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_, exc):
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, exc.detail)
        return JSONResponse({"code": code}, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_, __):
        return JSONResponse({"code": "invalid_request"}, status_code=422)

    @app.exception_handler(OperationalError)
    async def storage_error(_, exc):
        busy = getattr(exc.orig, "sqlite_errorcode", None) in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}
        return JSONResponse({"code": "storage_busy" if busy else "storage_unavailable"}, status_code=503)

    @app.middleware("http")
    async def private_responses(request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    def require_origin(request: Request):
        if request.headers.get("origin") != settings.public_origin:
            raise HTTPException(403, "invalid_origin")

    def authenticated(request: Request, session: Session):
        raw_token = request.cookies.get(COOKIE, "")
        login_session = session.get(LoginSession, token_hash(raw_token))
        if not login_session or login_session.expires_at <= int(clock()):
            raise HTTPException(401, "session_required")
        user = session.get(User, login_session.user_id)
        if not user or user.disabled or not session.get(ScopeGrant, (user.id, login_session.scope)):
            raise HTTPException(401, "session_required")
        return user, login_session, raw_token

    def view(session, user, login_session, raw_token):
        return SessionView(
            username=user.username, role=user.role, scope=login_session.scope,
            allowed_scopes=list(session.scalars(select(ScopeGrant.scope).where(
                ScopeGrant.user_id == user.id).order_by(ScopeGrant.scope))),
            is_test_owner=user.is_test_owner,
            effective_test_owner=user.is_test_owner and login_session.scope == "test",
            permissions=permissions(user, login_session.scope), csrf_token=csrf_token(raw_token),
        )

    def authorize(request, session, scope, action=None):
        user, login_session, raw_token = authenticated(request, session)
        if not session.get(ScopeGrant, (user.id, scope)):
            raise HTTPException(403, 'scope_forbidden')
        if scope != login_session.scope:
            raise HTTPException(409, 'scope_mismatch')
        if action:
            require_origin(request)
            if not hmac.compare_digest(request.headers.get('x-csrf-token', ''), csrf_token(raw_token)):
                raise HTTPException(403, 'csrf_failed')
            if action not in permissions(user, scope):
                raise HTTPException(403, 'action_forbidden')
        return user

    from .imports import register_import_routes
    register_import_routes(app, settings, database, authorize)
    from .analyses import register_analysis_routes
    register_analysis_routes(app, settings, database, authorize)
    from .decisions import register_decision_routes
    register_decision_routes(app, settings, database, authorize)
    from .scenarios import register_scenario_routes
    register_scenario_routes(app, settings, database, authorize)
    from .ai_routes import register_ai_routes
    register_ai_routes(app,settings,database,authorize)

    @app.get("/api/session", response_model=SessionView)
    def current(request: Request):
        with Session(database.engine) as session:
            return view(session, *authenticated(request, session))

    @app.post("/api/session/login", response_model=SessionView)
    def login(body: Login, request: Request, response: Response):
        require_origin(request)
        with Session(database.engine) as session:
            user = session.scalar(select(User).where(User.username == body.username))
            try:
                valid = user is not None and password_hasher.verify(user.password_hash, body.password)
            except VerificationError:
                valid = False
            if not valid or user.disabled:
                raise HTTPException(401, "invalid_credentials")
            user_id = user.id
        raw_token = secrets.token_urlsafe(32)
        with database.write() as session:
            user = session.get(User, user_id)
            if user.disabled:
                raise HTTPException(401, "invalid_credentials")
            scope = session.scalar(select(ScopeGrant.scope).where(
                ScopeGrant.user_id == user.id).order_by(ScopeGrant.scope))
            if scope is None:
                raise HTTPException(403, "scope_forbidden")
            login_session = LoginSession(token_hash=token_hash(raw_token), user_id=user.id,
                                         scope=scope, expires_at=int(clock()) + settings.session_seconds)
            session.add(login_session)
            session.flush()
            result = view(session, user, login_session, raw_token)
        response.set_cookie(COOKIE, raw_token, max_age=settings.session_seconds, httponly=True,
                            secure=settings.secure_cookies, samesite="lax", path="/api")
        return result

    @app.post("/api/session/logout", status_code=204)
    def logout(request: Request, response: Response):
        require_origin(request)
        with database.write() as session:
            _, login_session, raw_token = authenticated(request, session)
            if not hmac.compare_digest(request.headers.get("x-csrf-token", ""), csrf_token(raw_token)):
                raise HTTPException(403, "csrf_failed")
            session.delete(login_session)
        response.delete_cookie(COOKIE, path="/api", secure=settings.secure_cookies,
                               httponly=True, samesite="lax")

    @app.post("/api/session/scope", response_model=SessionView)
    def change_scope(body: ScopeChange, request: Request):
        require_origin(request)
        with database.write() as session:
            user, login_session, raw_token = authenticated(request, session)
            if not hmac.compare_digest(request.headers.get("x-csrf-token", ""), csrf_token(raw_token)):
                raise HTTPException(403, "csrf_failed")
            if not session.get(ScopeGrant, (user.id, body.scope)):
                raise HTTPException(403, "scope_forbidden")
            login_session.scope = body.scope
            session.flush()
            return view(session, user, login_session, raw_token)

    @app.get("/api/workspaces/{scope}", response_model=WorkspaceView)
    def workspace(scope: Scope, request: Request):
        with Session(database.engine) as session:
            user, login_session, _ = authenticated(request, session)
            if not session.get(ScopeGrant, (user.id, scope)):
                raise HTTPException(403, "scope_forbidden")
            if scope != login_session.scope:
                raise HTTPException(409, "scope_mismatch")
            return WorkspaceView(scope=scope, username=user.username,
                                 permissions=permissions(user, scope),
                                 effective_test_owner=user.is_test_owner and scope == "test")

    frontend = Path(__file__).resolve().parent.parent / "frontend" / "dist"
    if (frontend / "assets").is_dir():
        from fastapi.staticfiles import StaticFiles
        app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    @app.get("/login", include_in_schema=False)
    @app.get("/workspaces/{scope}", include_in_schema=False)
    def index():
        if not (frontend / "index.html").is_file():
            raise HTTPException(404, "frontend_not_built")
        return FileResponse(frontend / "index.html", headers={"Cache-Control": "no-cache"})

    return app


app = create_app()
