import hashlib
import logging
import secrets
import threading
import time
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response

from backend.database.connection import connect
from backend.mail import deliver
from schemas.auth import Account, ChangePassword, Credentials, EmailRequest, ResetPassword, TokenRequest

logger = logging.getLogger("chainreaction")

COOKIE = "chainreaction_session"

hasher = PasswordHasher(memory_cost=19456, time_cost=2, parallelism=1)
dummy_hash = hasher.hash(secrets.token_urlsafe())
slots = threading.BoundedSemaphore(2)


router = APIRouter(prefix="/auth", tags=["Authentication"])


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def signed_in(request: Request) -> Account:
    token = request.cookies.get(COOKIE, "")
    with connect(request.app.state.database) as db:
        row = db.execute("""
            SELECT u.id AS user_id, u.email, u.email_verified, w.id AS workspace_id
            FROM sessions s JOIN users u ON u.id=s.user_id
            JOIN workspaces w ON w.user_id=u.id
            WHERE s.token_hash=? AND s.expires_at>?
        """, (digest(token), int(time.time()))).fetchone()
    if not row:
        raise HTTPException(401, "Sign in required")
    return Account(**dict(row))


def current_account(request: Request, account: Account = Depends(signed_in)) -> Account:
    if request.app.state.settings.production and not account.email_verified:
        raise HTTPException(403, "Verify your email to access the workspace")
    return account


def start_session(db, request, response, account):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    ttl = request.app.state.settings.session_hours * 3600
    db.execute("DELETE FROM sessions WHERE expires_at<=? OR token_hash=?",
               (now, digest(request.cookies.get(COOKIE, ""))))
    db.execute("INSERT INTO sessions VALUES (?,?,?)",
               (digest(token), str(account.user_id), now + ttl))
    response.set_cookie(COOKIE, token, max_age=ttl, httponly=True, samesite="lax",
                        secure=request.app.state.settings.app_origin.startswith("https://"))
    return account


@router.post("/register", status_code=201)
def register(data: Credentials, request: Request, response: Response, tasks: BackgroundTasks) -> Account:
    account = Account(user_id=uuid4(), workspace_id=uuid4(), email=data.email.lower())
    with slots:
        encoded = hasher.hash(data.password.get_secret_value())
    with connect(request.app.state.database) as db:
        created = db.execute("""
            INSERT INTO users(id,email,password_hash) VALUES (?,?,?)
            ON CONFLICT(email) DO NOTHING
        """, (str(account.user_id), account.email, encoded))
        if not created.rowcount:
            raise HTTPException(409, "Email already registered")
        db.execute("INSERT INTO workspaces(id,user_id) VALUES (?,?)",
                   (str(account.workspace_id), str(account.user_id)))
        start_session(db, request, response, account)
    tasks.add_task(issue_code, request.app.state.settings, account.email, "verify")
    return account


async def limit_login(data: Credentials, request: Request):
    state = request.app.state
    retry = state.limits.retry_after(("login", digest(data.email.lower())), state.settings.auth_per_minute)
    if retry:
        raise HTTPException(429, "Too many requests", headers={"Retry-After": str(retry)})
    return data


@router.post("/login")
def login(request: Request, response: Response, data: Credentials = Depends(limit_login)) -> Account:
    with connect(request.app.state.database) as db:
        row = db.execute("""
            SELECT u.id AS user_id, u.email, u.email_verified, u.password_hash, w.id AS workspace_id
            FROM users u JOIN workspaces w ON w.user_id=u.id WHERE u.email=?
        """, (data.email.lower(),)).fetchone()
        with slots:
            try:
                hasher.verify(row["password_hash"] if row else dummy_hash,
                              data.password.get_secret_value())
            except VerifyMismatchError:
                raise HTTPException(401, "Invalid email or password") from None
        db.execute("BEGIN IMMEDIATE")
        if not row or not db.execute("SELECT 1 FROM users WHERE id=? AND password_hash=?",
                                     (row["user_id"], row["password_hash"])).fetchone():
            raise HTTPException(401, "Invalid email or password")
        return start_session(db, request, response, Account(**dict(row)))


@router.get("/me")
def me(account: Account = Depends(signed_in)) -> Account:
    return account


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response):
    with connect(request.app.state.database) as db:
        db.execute("DELETE FROM sessions WHERE token_hash=?",
                   (digest(request.cookies.get(COOKIE, "")),))
    response.delete_cookie(COOKIE)


def issue_code(settings, email, purpose):
    # A single current code per account and purpose. Never hold a write lock during SMTP.
    minutes = 15 if purpose == "reset" else 60
    now = int(time.time())
    token = secrets.token_urlsafe(32)
    try:
        with connect(settings.database_path) as db:
            db.execute("BEGIN IMMEDIATE")
            user = db.execute("SELECT id, email_verified FROM users WHERE email=?", (email,)).fetchone()
            if not user or (purpose == "verify" and user["email_verified"]):
                return
            db.execute("DELETE FROM auth_tokens WHERE expires_at<=?", (now,))
            expires = now + minutes * 60
            issued = db.execute("""
                INSERT INTO auth_tokens(token_hash,user_id,purpose,expires_at) VALUES(?,?,?,?)
                ON CONFLICT(user_id,purpose) DO UPDATE SET
                    token_hash=excluded.token_hash, expires_at=excluded.expires_at
                WHERE auth_tokens.expires_at <= excluded.expires_at - 60
            """, (digest(token), user["id"], purpose, expires))
            if not issued.rowcount:
                return
        deliver(settings, email, purpose, token, minutes)
    except Exception as exc:
        logger.error("mail_failure purpose=%s error=%s", purpose, type(exc).__name__)


def invalid_code():
    return HTTPException(400, "Invalid or expired code")


@router.post("/resend-verification", status_code=202)
def resend_verification(request: Request, tasks: BackgroundTasks, account: Account = Depends(signed_in)):
    tasks.add_task(issue_code, request.app.state.settings, account.email, "verify")
    return {"message": "Verification requested"}


@router.post("/verify-email", status_code=204)
def verify_email(data: TokenRequest, request: Request, account: Account = Depends(signed_in)):
    with connect(request.app.state.database) as db:
        result = db.execute("""
            DELETE FROM auth_tokens WHERE user_id=? AND purpose='verify' AND token_hash=? AND expires_at>?
        """, (str(account.user_id), digest(data.token.get_secret_value()), int(time.time())))
        if not result.rowcount:
            raise invalid_code()
        db.execute("UPDATE users SET email_verified=1 WHERE id=?", (str(account.user_id),))


@router.post("/forgot-password", status_code=202)
def forgot_password(data: EmailRequest, request: Request, tasks: BackgroundTasks):
    tasks.add_task(issue_code, request.app.state.settings, data.email.lower(), "reset")
    return {"message": "If the account exists, a reset code will be sent"}


def replace_password(db, user_id, encoded):
    db.execute("UPDATE users SET password_hash=? WHERE id=?", (encoded, user_id))
    db.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
    db.execute("DELETE FROM auth_tokens WHERE user_id=?", (user_id,))


@router.post("/reset-password", status_code=204)
def reset_password(data: ResetPassword, request: Request, response: Response):
    token_hash = digest(data.token.get_secret_value())
    with connect(request.app.state.database) as db:
        if not db.execute("SELECT 1 FROM auth_tokens WHERE token_hash=? AND purpose='reset' AND expires_at>?",
                          (token_hash, int(time.time()))).fetchone():
            raise invalid_code()
        with slots:
            encoded = hasher.hash(data.new_password.get_secret_value())
        row = db.execute("""
            DELETE FROM auth_tokens WHERE token_hash=? AND purpose='reset' AND expires_at>? RETURNING user_id
        """, (token_hash, int(time.time()))).fetchone()
        if not row:
            raise invalid_code()
        replace_password(db, row["user_id"], encoded)
    response.delete_cookie(COOKIE)


@router.post("/change-password", status_code=204)
def change_password(data: ChangePassword, request: Request, response: Response,
                    account: Account = Depends(signed_in)):
    user_id = str(account.user_id)
    with connect(request.app.state.database) as db:
        old = db.execute("SELECT password_hash FROM users WHERE id=?", (user_id,)).fetchone()[0]
        with slots:
            try:
                hasher.verify(old, data.current_password.get_secret_value())
            except VerifyMismatchError:
                raise HTTPException(401, "Incorrect password") from None
            encoded = hasher.hash(data.new_password.get_secret_value())
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM users WHERE id=? AND password_hash=?", (user_id, old)).fetchone():
            raise HTTPException(409, "Credentials changed, sign in again")
        replace_password(db, user_id, encoded)
    response.delete_cookie(COOKIE)


@router.post("/logout-all", status_code=204)
def logout_all(request: Request, response: Response, account: Account = Depends(signed_in)):
    with connect(request.app.state.database) as db:
        db.execute("DELETE FROM sessions WHERE user_id=?", (str(account.user_id),))
    response.delete_cookie(COOKIE)
