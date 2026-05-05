from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    db_server: str
    db_port: int = 1433
    db_name: str
    db_user: str
    db_password: str
    app_env: str = "production"
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    @property
    def db_url(self) -> str:
        return (
            f"mssql+pyodbc://{self.db_user}:{self.db_password}"
            f"@{self.db_server}:{self.db_port}/{self.db_name}"
            f"?driver=ODBC+Driver+17+for+SQL+Server"
        )

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache
def get_settings() -> Settings:
    return Settings()