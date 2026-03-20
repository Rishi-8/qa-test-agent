from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    AWS_API_KEY: str | None = None
    AWS_API_URL: str | None = "https://z9dzgw1de2.execute-api.us-east-1.amazonaws.com/prod/invoke"
    AWS_REGION: str = "us-east-1"
    TARGET_URL: str = "https://thegoodbug.com"
    DISCOVERY_MODEL: str = "moonshotai.kimi-k2.5"
    LLM_MODEL: str = "moonshotai.kimi-k2.5"
    HEADLESS: bool = True
    MAX_STEPS_PER_TEST: int = 20
    MAX_DISCOVERY_STEPS: int = 40
    REPORTS_DIR: str = "reports"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


def get_settings() -> Settings:
    return Settings()
