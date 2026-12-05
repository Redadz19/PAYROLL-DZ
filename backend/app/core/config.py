from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "PAYROLL-DZ"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    # SQLite keeps local development server-free. Set DATABASE_URL to use PostgreSQL.
    database_url: str = "sqlite:///./payroll_dz.db"
    secret_key: str = "development-only-change-this-secret"
    cors_origins: list[str] = ["http://localhost:5173"]

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
