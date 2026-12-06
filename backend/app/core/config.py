from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "PAYROLL-DZ"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    # SQLite keeps local development server-free. Set DATABASE_URL to use PostgreSQL.
    database_url: str = "sqlite:///./payroll_dz.db"
    secret_key: str = "development-only-change-this-secret"
    cors_origins: list[str] = ["http://localhost:5173"]
    access_token_expire_minutes: int = 30
    documents_storage_dir: str = "./private_documents"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def validate_security_settings(self):
        if self.access_token_expire_minutes < 5 or self.access_token_expire_minutes > 1440:
            raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES must be between 5 and 1440")
        if self.app_env.lower() == "production":
            if self.secret_key == "development-only-change-this-secret" or (self.secret_key.lower().startswith("replace-with") or self.secret_key.lower().startswith("change-this")) or len(self.secret_key) < 32:
                raise ValueError("Production requires a unique SECRET_KEY of at least 32 characters")
        return self


settings = Settings()
