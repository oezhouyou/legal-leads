from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    database_url: str = "postgresql+psycopg://leads:leads@db:5432/leads"

    # Auth
    internal_api_key: str = "supersecret"

    # Resume storage
    resume_storage_dir: str = "/var/lib/leads/resumes"
    max_resume_bytes: int = 10 * 1024 * 1024  # 10 MB
    allowed_resume_types: set[str] = {
        "application/pdf",
        "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }

    # Email
    smtp_host: str = "mailhog"
    smtp_port: int = 1025
    smtp_from: str = "no-reply@example.local"
    attorney_notification_email: str = "attorney@example.local"

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
