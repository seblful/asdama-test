"""Application settings, loaded and validated with pydantic-settings."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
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
    clarity: str = Field(
        default="data/models/clarity-siglip2-so400m-patch14-384-ozon-wb-b4-20261218-1819.json",
        description="Probe that tells a photo whose toy cannot be made out, from "
        "`train-clarity`; without it such photos are reported as not found",
    )
    adapter: str = Field(
        default="data/models/siglip2-so400m-patch14-384-ozon-wb-b4-20261218-1819.safetensors",
        description="Fine-tuned last blocks of the embedder, from `finetune`; the base "
        "model is used when the file is missing or the value empty",
    )
    detector: str = Field(
        default="data/models/yoloe-26s-toy.torchscript",
        description="Toy detector exported by scripts/train_detector.py; photos are "
        "not cropped when the file is missing or the value empty",
    )
    detector_threshold: float = Field(
        default=0.25, ge=0, le=1, description="Lowest confidence counted as a toy"
    )
    device: Literal["auto", "cpu", "cuda"] = Field(
        default="auto", description="Torch device; auto picks CUDA when available"
    )


class MatchSettings(BaseModel):
    """Decision thresholds group, calibrated by the `evaluate` command."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    accept: float = Field(
        default=0.2045,
        ge=-4,
        le=4,
        description="Lowest best-card score (CSLS-corrected) counted as found",
    )
    margin: float = Field(
        default=0.095,
        ge=0,
        le=2,
        description="Lead over the runner-up that makes a match exact",
    )


class CheckSettings(BaseModel):
    """Gemini decision model that checks the search's best cards.

    Its thresholds are calibrated by the `evaluate` command.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    model: str = Field(
        default="gemini-decision-2",
        description="Gemini decision model that checks the top cards; empty turns the "
        "check off",
    )
    api_key: SecretStr = Field(
        default=SecretStr(""),
        description="Gemini API key; empty reads GEMINI_API_KEY, and with neither "
        "the check is off",
    )
    proxy: SecretStr = Field(
        default=SecretStr(""),
        description="Proxy for the Gemini calls only; empty follows HTTPS_PROXY",
    )
    timeout: float = Field(
        default=30,
        gt=0,
        le=300,
        description="Seconds to wait for Gemini before answering from the search alone",
    )
    accept: float = Field(
        default=0.9743,
        ge=0,
        le=1,
        description="Lowest chance that the best checked card is the photo's product",
    )
    margin: float = Field(
        default=0.1,
        ge=0,
        le=1,
        description="Lead over the runner-up's chance that makes a match exact",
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
    check: CheckSettings = Field(default_factory=CheckSettings)

    model_config = SettingsConfigDict(
        # Keeps generic names the platform sets, such as HOST or PORT, from colliding.
        env_prefix="ASDAMA_TEST_",
        env_nested_delimiter="__",
        frozen=True,
    )
