"""Application settings, loaded from env.

Every field uses an explicit `validation_alias` so the .env names are
unambiguous (no implicit prefix mangling). Tunables are GREENWAVE_*;
vendor creds use their conventional names (OPENAI_API_KEY, SUPABASE_URL).
"""

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    mode: Literal["mock", "live"] = Field("mock", validation_alias="GREENWAVE_MODE")

    # Supabase
    supabase_url: str = Field("", validation_alias="SUPABASE_URL")
    supabase_service_key: str = Field("", validation_alias="SUPABASE_SERVICE_KEY")
    supabase_db_url: str = Field("", validation_alias="SUPABASE_DB_URL")

    # OpenAI
    openai_api_key: str = Field("", validation_alias="OPENAI_API_KEY")
    openai_model_cheap: str = Field(
        "gpt-4o-mini", validation_alias="GREENWAVE_OPENAI_MODEL_CHEAP"
    )
    openai_model_smart: str = Field(
        "gpt-4.1", validation_alias="GREENWAVE_OPENAI_MODEL_SMART"
    )

    # Google Maps
    google_maps_api_key: str = Field("", validation_alias="GOOGLE_MAPS_API_KEY")

    # LangSmith
    langsmith_project: str = Field("greenwave", validation_alias="LANGSMITH_PROJECT")
    langsmith_tracing: bool = Field(False, validation_alias="LANGSMITH_TRACING")

    # Tunables
    monitor_tick_seconds: int = Field(5, validation_alias="GREENWAVE_MONITOR_TICK_SECONDS")
    corridor_width_m: int = Field(200, validation_alias="GREENWAVE_CORRIDOR_WIDTH_M")
    reroute_eta_drift: float = Field(0.20, validation_alias="GREENWAVE_REROUTE_ETA_DRIFT")
    reroute_offpath_m: int = Field(50, validation_alias="GREENWAVE_REROUTE_OFFPATH_M")
    max_monitor_iterations: int = Field(
        200, validation_alias="GREENWAVE_MAX_MONITOR_ITERATIONS"
    )

    # Demo speed multiplier — sim speed is scaled by this so the ambulance
    # visibly reaches the hospital in a reasonable wall-clock time for the
    # demo. 1.0 = realistic, 5.0 = G-10 → Shifa in ~85s wall time.
    demo_speed_multiplier: float = Field(
        5.0, validation_alias="GREENWAVE_DEMO_SPEED_MULTIPLIER"
    )

    # Severity → ambulance speed (used by simulation_runner). Not env-overridable.
    severity_speed_kph: dict[str, int] = {
        "critical": 60,
        "urgent": 45,
        "routine": 40,
    }

    @property
    def is_mock(self) -> bool:
        return self.mode == "mock"


settings = Settings()
