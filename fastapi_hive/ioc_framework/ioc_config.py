from typing import Any

from pydantic import BaseModel, Field


class IoCConfig(BaseModel):
    FOUNDATION_PACKAGE_PATH: str = "./foundation"
    API_PREFIX: str = ""
    ENDPOINT_PACKAGE_PATHS: list[str] = ["./endpoints"]
    ACTIVE_PROFILES: list[str] = Field(default_factory=list)
    FEATURES: dict[str, Any] = Field(default_factory=dict)
    AUTOCONFIGURE_ENABLED: bool = True
    AUTOCONFIGURE_IMPORTS: list[str] = Field(default_factory=list)
    AUTOCONFIGURE_EXCLUDE: list[str] = Field(default_factory=list)
    RUNNER_IMPORTS: list[str] = Field(default_factory=list)
    ENABLE_PROCESS_TIME_HEADER: bool = False
