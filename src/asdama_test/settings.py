"""Application settings, loaded and validated with pydantic-settings."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class LoggingSettings(BaseModel):
    """Logging settings group."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    format: Literal["text", "json"] = Field(
        default="text", description="Console log format"
    )
    level: LogLevel = Field(default="INFO", description="Lowest level that is logged")

    @field_validator("level", mode="before")
    @classmethod
    def _upper_case_level(cls, value: object) -> object:
        """Accept the level in any letter case, as in `LEVEL=info`."""
        return value.upper() if isinstance(value, str) else value


class DataSettings(BaseModel):
    """Dataset location and download settings group."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    dir: Path = Field(default=Path("data"), description="Root of the dataset and index")
    concurrency: int = Field(default=8, ge=1, le=32, description="Parallel downloads")


class ModelSettings(BaseModel):
    """Vision model settings group."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    embedder: str = Field(
        default="google/siglip2-so400m-patch14-384",
        description="Hugging Face image embedding model",
    )
    adapter: str = Field(
        default="",
        description="Fine-tuned last blocks of the embedder, from `finetune`; empty "
        "keeps the base model",
    )
    detector: str = Field(
        default="IDEA-Research/grounding-dino-tiny",
        description="Zero-shot detector that crops the toy; empty disables cropping",
    )
    detector_prompt: str = Field(
        default="a toy.", description="What the detector looks for"
    )
    device: Literal["auto", "cpu", "cuda"] = Field(
        default="auto", description="Torch device; auto picks CUDA when available"
    )


class MatchSettings(BaseModel):
    """Decision thresholds group, calibrated by the `evaluate` command."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    accept: float = Field(
        default=0.1325,
        ge=-4,
        le=4,
        description="Lowest best-card score (CSLS-corrected) counted as found",
    )
    margin: float = Field(
        default=0.03,
        ge=0,
        le=2,
        description="Lead over the runner-up that makes a match exact",
    )


class Settings(BaseSettings):
    """Application settings, read from variables prefixed `ASDAMA_TEST_`.

    Groups are `__`-delimited, as in `ASDAMA_TEST_LOGGING__LEVEL`.

    Constructor arguments win over environment variables, which win over defaults. No
    dotenv file is read: `uv run --env-file .env` loads one into the environment.
    """

    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    data: DataSettings = Field(default_factory=DataSettings)
    model: ModelSettings = Field(default_factory=ModelSettings)
    match: MatchSettings = Field(default_factory=MatchSettings)

    model_config = SettingsConfigDict(
        # Keeps generic names the platform sets, such as HOST or PORT, from colliding.
        env_prefix="ASDAMA_TEST_",
        env_nested_delimiter="__",
        frozen=True,
    )
