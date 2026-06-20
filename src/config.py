from functools import lru_cache
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Shahid Fakhrizadeh School ERP Bot V2"
    school_name: str = "مدرسه متوسطه اول پسرانه شهید فخری‌زاده"
    bot_token: str = Field(default="", alias="BOT_TOKEN")
    database_url: str = Field(default="sqlite+aiosqlite:///./school.db", alias="DATABASE_URL")
    public_base_url: str = Field(default="http://localhost:8000", alias="PUBLIC_BASE_URL")
    host: str = Field(default="0.0.0.0", alias="HOST")
    asgi_app: str = Field(default="src.main:app", alias="ASGI_APP")
    webhook_secret: str = Field(default="change-this-secret", alias="WEBHOOK_SECRET")
    porsline_webhook_secret: str | None = Field(default=None, alias="PORSLINE_WEBHOOK_SECRET")
    default_academic_year: str = Field(default="1405-1406", alias="DEFAULT_ACADEMIC_YEAR")
    porsline_form_1_id: int = Field(default=1, alias="PORSLINE_FORM_1_ID")
    porsline_form_2_id: int = Field(default=2, alias="PORSLINE_FORM_2_ID")
    admin_bale_ids: str = Field(default="", alias="ADMIN_BALE_IDS")
    support_bale_ids: str = Field(default="", alias="SUPPORT_BALE_IDS")
    porsline_registration_url: str = Field(default="https://survey.porsline.ir/s/registration", alias="PORSLINE_REGISTRATION_URL")
    porsline_commission_url: str = Field(default="https://survey.porsline.ir/s/commission", alias="PORSLINE_COMMISSION_URL")
    porsline_documents_url: str = Field(default="https://survey.porsline.ir/s/documents", alias="PORSLINE_DOCUMENTS_URL")
    returning_visit_days: str = Field(default="1405/04/10,1405/04/11,1405/04/12", alias="RETURNING_VISIT_DAYS")
    porsline_volunteer_url: str = Field(default="https://survey.porsline.ir/s/volunteer", alias="PORSLINE_VOLUNTEER_URL")
    payment_gateway_url: str = Field(default="https://payment.example.ir/school", alias="PAYMENT_GATEWAY_URL")
    donation_url: str = Field(default="https://payment.example.ir/donation", alias="DONATION_URL")
    broadcast_sleep_seconds: float = Field(default=0.1, alias="BROADCAST_SLEEP_SECONDS")
    port: int = Field(default=8000, alias="PORT")

    @field_validator("database_url")
    @classmethod
    def normalize_postgres_url(cls, value: str) -> str:
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+asyncpg://", 1)
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+asyncpg://", 1)
        return value

    def admin_ids(self) -> set[int]:
        return {int(item.strip()) for item in self.admin_bale_ids.split(",") if item.strip().isdigit()}

    def support_ids(self) -> set[int]:
        return {int(item.strip()) for item in self.support_bale_ids.split(",") if item.strip().isdigit()}

    def visit_days(self) -> list[str]:
        return [item.strip() for item in self.returning_visit_days.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
