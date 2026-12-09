from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://deal:deal@localhost:5433/deal"
    frontend_base_url: str = "http://localhost:3000"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = False
    smtp_from: str = "Deal Marketplace <no-reply@localhost>"
    cookie_secure: bool = False
    upload_dir: str = "/data/uploads"
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    # Shared key the Grok agents send in X-API-Key (feature 13). Empty disables the endpoint.
    agent_api_key: str = ""


settings = Settings()
