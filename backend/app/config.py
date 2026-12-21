from pathlib import Path
from dotenv import load_dotenv
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
DEFAULT_SQLITE_URL = f"sqlite:///{(BACKEND_DIR / 'media_tracker.db').as_posix()}"

load_dotenv(ROOT_DIR / ".env", override=False)
load_dotenv(BACKEND_DIR / ".env", override=True)


class Settings(BaseSettings):
    app_name: str = "Universal Media Tracker"
    app_env: str = "development"
    database_url: str = DEFAULT_SQLITE_URL
    database_url_unpooled: str | None = None
    tmdb_api_key: str | None = None
    musicbrainz_user_agent: str = "UniversalMediaTracker/0.1 (dinakaran.v2004@gmail.com)"
    neon_branch: str | None = None
    neon_branch_id: str | None = None
    neon_function_host_suffix: str | None = None
    jwt_secret_key: str = "change-me-in-env"
    access_token_expire_days: int = 7
    invite_code: str | None = None
    invite_codes: str | None = None
    registration_enabled: bool = True
    max_users: int | None = 10
    cors_origins: str = "http://localhost:8000,http://127.0.0.1:8000"
    cache_dir: str | None = None
    cache_ttl_seconds: int = 300

    model_config = SettingsConfigDict(extra="ignore")

    def valid_invite_codes(self) -> set[str]:
        codes: set[str] = set()
        if self.invite_code and self.invite_code.strip():
            codes.add(self.invite_code.strip())
        if self.invite_codes:
            codes.update(c.strip() for c in self.invite_codes.split(",") if c.strip())
        return codes

    @model_validator(mode="after")
    def validate_auth_settings(self) -> "Settings":
        if self.access_token_expire_days < 1:
            raise ValueError("ACCESS_TOKEN_EXPIRE_DAYS must be at least 1")
        if self.app_env.lower() in {"prod", "production"} and len(self.jwt_secret_key) < 32:
            raise ValueError("JWT_SECRET_KEY must contain at least 32 characters in production")
        return self


settings = Settings()