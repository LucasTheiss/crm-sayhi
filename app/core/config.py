from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # hide_input_in_errors: erro de validação não imprime o segredo no log
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    database_url: str = "postgresql+psycopg://crm:crm@localhost:5432/crm"
    jwt_secret: str = Field(min_length=32)  # sem padrão: a API não sobe sem segredo próprio
    jwt_algorithm: str = "HS256"


settings = Settings()
