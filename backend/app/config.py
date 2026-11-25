from functools import lru_cache
from pathlib import Path
import json
from pydantic import field_validator
from urllib.parse import urlsplit

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    supabase_url: str | None = None
    supabase_anon_key: str | None = None
    supabase_service_role_key: str | None = None
    cors_origins: str = "https://campus-study-hub-eta.vercel.app,http://localhost:5173,http://127.0.0.1:5173"
    session_cookie_secure: bool = True
    session_cookie_same_site: str = "none"

    @field_validator("session_cookie_same_site")
    @classmethod
    def valid_same_site(cls, value: str) -> str:
        normalized = value.lower()
        if normalized not in {"lax", "strict", "none"}:
            raise ValueError("SESSION_COOKIE_SAME_SITE must be lax, strict, or none.")
        return normalized

    @field_validator("cors_origins")
    @classmethod
    def valid_cors_origins(cls, value: str) -> str:
        """Accept Render's plain string or a JSON list, but never allow wildcards."""
        raw_value = value.strip()
        if raw_value.startswith("["):
            try:
                origins = json.loads(raw_value)
            except json.JSONDecodeError as error:
                raise ValueError("CORS_ORIGINS must be comma-separated origins or a JSON list.") from error
            if not isinstance(origins, list) or not all(isinstance(origin, str) for origin in origins):
                raise ValueError("CORS_ORIGINS JSON value must be a list of origins.")
            raw_value = ",".join(origins)
        origins = [origin.strip().rstrip("/") for origin in raw_value.split(",") if origin.strip()]
        if not origins:
            raise ValueError("CORS_ORIGINS must contain at least one browser origin.")
        if "*" in origins:
            raise ValueError("CORS_ORIGINS cannot contain '*' when cookies are enabled.")
        for origin in origins:
            parsed = urlsplit(origin)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.path or parsed.query or parsed.fragment:
                raise ValueError("Each CORS origin must be an origin such as https://example.com.")
        return ",".join(origins)

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def require_supabase_auth(self) -> tuple[str, str]:
        if not self.supabase_url or not self.supabase_anon_key:
            raise RuntimeError(
                "Supabase configuration is incomplete. Set SUPABASE_URL and SUPABASE_ANON_KEY "
                "in the backend service environment. A local backend/.env is only used for development."
            )
        parsed = urlsplit(self.supabase_url.strip())
        if parsed.scheme != "https" or not parsed.netloc:
            raise RuntimeError("SUPABASE_URL must be the HTTPS project API origin from Supabase Project Settings.")
        return f"{parsed.scheme}://{parsed.netloc}", self.supabase_anon_key

    def require_supabase_admin(self) -> tuple[str, str, str]:
        url, anon_key = self.require_supabase_auth()
        if not self.supabase_service_role_key:
            raise RuntimeError(
                "Supabase administrator configuration is incomplete. Set SUPABASE_SERVICE_ROLE_KEY "
                "in the backend service environment."
            )
        return url, anon_key, self.supabase_service_role_key


@lru_cache
def get_settings() -> Settings:
    return Settings()
