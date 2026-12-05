from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(hide_input_in_errors=True)

    app_env: Literal["development", "production"] = "development"
    db_host: str = "db"
    db_name: str
    db_password: SecretStr

    dashboard_origin: str = "http://127.0.0.1:8000"
    dashboard_secure_cookie: bool = False
    login_attempts: int = Field(30, ge=5, le=120)
    login_window_seconds: int = Field(60, ge=15, le=300)
    ingest_api_key: SecretStr = Field(min_length=32)

    @model_validator(mode="after")
    def validate_access(self):
        if self.db_password == self.ingest_api_key:
            raise ValueError("Database and ingestion credentials must be distinct.")
        if self.app_env == "production" and (
            not self.dashboard_secure_cookie or not self.dashboard_origin.startswith("https://")
        ):
            raise ValueError("Production dashboard requires HTTPS and Secure cookies.")
        return self

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username="cloudsentinel_app",
            password=self.db_password.get_secret_value(),
            host=self.db_host,
            database=self.db_name,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
