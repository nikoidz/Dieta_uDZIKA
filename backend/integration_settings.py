"""Konfiguracja usług odczytywana niezależnie, dopiero przy korzystaniu z danej usługi."""

from pydantic import Field, PositiveInt, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class PaymentSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="P24_", hide_input_in_errors=True)
    merchant_id: PositiveInt
    pos_id: PositiveInt
    api_key: SecretStr = Field(min_length=1)
    crc_key: SecretStr = Field(min_length=1)
    public_base_url: str = Field(default="", validation_alias="PUBLIC_BASE_URL")
    status_url: str | None = None
    return_url: str | None = None
    api_url: str | None = None


class GeocoderSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GEOCODER_", hide_input_in_errors=True)
    search_url: str = ""
    user_agent: str = "DietaUdzika/1.0"
    gus_enabled: bool = False
