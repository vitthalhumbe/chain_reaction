import os
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, model_validator
from starlette.config import Config


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, frozen=True)
    app_env: Literal["development", "production"] = "development"
    app_origin: str = "http://127.0.0.1:8000"
    frontend_origin: str | None = None
    database_path: Path = Path("chainreaction.db")
    session_hours: int = Field(default=168, ge=1, le=720)
    max_body_bytes: int = Field(default=262144, ge=1024, le=2097152)
    requests_per_minute: int = Field(default=240, ge=1, le=5000)
    auth_per_minute: int = Field(default=10, ge=1, le=100)
    job_queue_size: int = Field(default=3, ge=0, le=20)
    job_timeout_seconds: int = Field(default=180, ge=1, le=900)
    job_event_limit: int = Field(default=250, ge=1, le=1000)
    sse_heartbeat_seconds: int = Field(default=15, ge=1, le=60)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    mail_from: EmailStr | None = None
    outbox: Path = Path(".local-mail")

    @property
    def production(self):
        return self.app_env == "production"

    @property
    def origins(self):
        frontend = self.frontend_origin
        if frontend is None and not self.production and self.app_origin == "http://127.0.0.1:8000":
            frontend = "http://127.0.0.1:5173"
        return [self.app_origin] + ([frontend] if frontend else [])

    @model_validator(mode="after")
    def validate_environment(self):
        for origin in self.origins:
            url = urlsplit(origin)
            if (url.scheme not in ("http", "https") or not url.hostname or url.username is not None
                    or url.path or url.query or url.fragment or "*" in origin or url.port == 0
                    or any(c.isspace() for c in origin) or not origin.isascii()):
                raise ValueError("Use an exact HTTP(S) origin without a path or trailing slash")
            if self.production and url.scheme != "https":
                raise ValueError("Production requires HTTPS")
        if self.production and (not self.database_path.is_absolute() or not self.smtp_host):
            raise ValueError("Production requires an absolute DATABASE_PATH and SMTP_HOST")
        if self.smtp_host and not self.mail_from:
            raise ValueError("MAIL_FROM is required with SMTP")
        if bool(self.smtp_user) != bool(self.smtp_password.get_secret_value()):
            raise ValueError("Provide SMTP_USER and SMTP_PASSWORD together")
        return self


def load_settings(path=Path(".env")):
    config = Config(path if path.is_file() else None, environ=os.environ)
    values = {name: config(name.upper(), default=None) for name in Settings.model_fields}
    return Settings(**{k: v for k, v in values.items() if v is not None})
