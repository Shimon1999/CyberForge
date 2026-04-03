from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    redis_url: str

    jwt_secret_key: str
    jwt_refresh_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    anthropic_api_key: str = ""
    docker_host: str = "unix:///var/run/docker.sock"
    base_domain: str = "lvh.me"
    traefik_network: str = "traefik-public"
    deployment_mode: str = "cloud"


settings = Settings()
