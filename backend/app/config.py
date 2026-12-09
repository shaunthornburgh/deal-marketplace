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
    agent_api_key: str = ""

    def model_post_init(self, __context):
        # Laravel Cloud injects postgresql:// — rewrite it for asyncpg
        if self.database_url.startswith("postgresql://"):
            self.database_url = self.database_url.replace(
                "postgresql://", "postgresql+asyncpg://", 1
            )


settings = Settings()