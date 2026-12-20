from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    # созд словарь с параметрами 
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore", # пропускать поля .env, которых нет в нашем классе
    )

    app_title: str = "Интернет-магазин"
    debug: bool = False
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password: str
    auth_session_ttl_seconds: int = Field(default=3600, ge=60, le=86400)

settings = Settings()
