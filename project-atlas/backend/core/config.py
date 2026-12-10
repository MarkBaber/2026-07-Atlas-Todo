# Pydantic Settings loaded from .env — see .env.example. Includes SIM_MODE flag.
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    DATABASE_URL: str = "sqlite:///./atlas.db"
    SIM_MODE: bool = True
    ANTHROPIC_API_KEY: str = ""  # required only when SIM_MODE is false
    CLAUDE_MODEL: str = "claude-sonnet-4-6"
    TOKEN_WINDOW_HOURS: int = 5
    TOKEN_WINDOW_BUDGET: int = 1_000_000
    TODO_SCAN_ROOTS: str = ""  # colon-separated dirs to discover TODO.md files
    HOMELAB_APPS_TOML: str = "/srv/homelab/current/apps.toml"
    HOMELAB_STATE_DIR: str = "/srv/homelab/state"
    GITLAB_URL: str = "http://nightshift-vm"
    GITLAB_TOKEN: str = ""  # empty -> simulated GitLab answers
    APP_CATALOG: str = ""  # path to app_catalog.toml; empty -> data/app_catalog.toml in the repo
    HOST: str = "127.0.0.1"
    PORT: int = 8000

    @property
    def todo_scan_roots_list(self) -> list[str]:
        return [p for p in self.TODO_SCAN_ROOTS.split(":") if p]


def get_settings() -> Settings:
    return Settings()
