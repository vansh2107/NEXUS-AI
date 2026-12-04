"""Configuration loading and validation for NEXUS-AI."""

import hashlib
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ProjectConfig(BaseModel):
    """Project configuration settings."""

    path: str = Field(
        default=".",
        description="Path to the project root (relative or absolute)",
    )
    python_version: str = Field(
        default="3.12",
        description="Required Python version (e.g., '3.12', '3.13')",
    )
    source_directories: list[str] = Field(
        default_factory=lambda: ["src"],
        description="Directories containing source code to analyze",
        min_length=1,
    )
    test_directories: list[str] = Field(
        default_factory=lambda: ["tests"],
        description="Directories containing test files",
        min_length=1,
    )
    exclude_patterns: list[str] = Field(
        default_factory=lambda: [
            "**/__pycache__/**",
            "**/.venv/**",
            "**/venv/**",
            "**/env/**",
            "**/*.pyc",
        ],
        description="Glob patterns for files/directories to exclude from analysis",
    )


class TestExecutionConfig(BaseModel):
    """Test execution configuration."""

    command: str = Field(
        default="python -m pytest",
        description="Command to run baseline tests",
    )
    timeout_seconds: int = Field(
        default=300,
        ge=1,
        le=3600,
        description="Maximum time to allow for baseline test execution",
    )
    max_output_bytes: int = Field(
        default=1048576,
        ge=1024,
        le=104857600,
        description="Maximum bytes to capture from stdout/stderr",
    )
    capture_coverage: bool = Field(
        default=True,
        description="Whether to capture coverage data during baseline run",
    )
    working_directory: str | None = Field(
        default=None,
        description="Working directory for test execution (default: project root)",
    )
    environment_variables: dict[str, str] = Field(
        default_factory=dict,
        description="Additional environment variables for test execution",
    )


class PropertyBasedConfig(BaseModel):
    """Property-based testing configuration."""

    enabled: bool = Field(default=False, description="Enable property-based testing")
    properties_file: str = Field(
        default="", description="Path to properties configuration file (YAML/JSON)"
    )
    max_examples_per_property: int = Field(
        default=100,
        ge=1,
        le=10000,
        description="Maximum examples to generate per property",
    )
    phases: list[str] = Field(
        default_factory=lambda: ["explicit", "reuse", "generate", "shrink"],
        description="Hypothesis phases to run",
    )
    deadline_ms: int = Field(
        default=5000,
        ge=100,
        le=60000,
        description="Deadline for each test example in milliseconds",
    )
    seed: int | None = Field(default=None, description="Random seed for reproducibility")


class MetamorphicConfig(BaseModel):
    """Metamorphic testing configuration."""

    enabled: bool = Field(default=False, description="Enable metamorphic testing")
    relations_file: str = Field(
        default="", description="Path to metamorphic relations configuration file"
    )
    max_examples_per_relation: int = Field(
        default=50,
        ge=1,
        le=1000,
        description="Maximum examples to test per relation",
    )
    seed: int | None = Field(default=None, description="Random seed for reproducibility")


class MutationConfig(BaseModel):
    """Mutation testing configuration."""

    enabled: bool = Field(default=False, description="Enable mutation testing")
    target_paths: list[str] = Field(
        default_factory=lambda: ["src"],
        description="Paths to mutate (files or directories)",
        min_length=1,
    )
    operators: list[str] = Field(
        default_factory=lambda: ["AOR"],
        description="Mutation operators to apply",
        min_length=1,
    )
    max_mutants: int = Field(
        default=100,
        ge=1,
        le=10000,
        description="Maximum mutants to generate and test",
    )
    timeout_per_mutant_seconds: int = Field(
        default=30,
        ge=1,
        le=300,
        description="Timeout for testing each mutant",
    )
    parallel_workers: int = Field(
        default=1,
        ge=1,
        le=64,
        description="Number of parallel workers for mutation testing",
    )
    seed: int | None = Field(default=None, description="Random seed for reproducibility")


class StaticAnalysisConfig(BaseModel):
    """Static analysis configuration."""

    enabled: bool = Field(default=False, description="Enable static analysis")
    checks: list[str] = Field(default_factory=list, description="Static analysis checks to run")


class VerificationConfig(BaseModel):
    """Verification methods configuration."""

    property_based: PropertyBasedConfig = Field(default_factory=PropertyBasedConfig)
    metamorphic: MetamorphicConfig = Field(default_factory=MetamorphicConfig)
    mutation: MutationConfig = Field(default_factory=MutationConfig)
    static_analysis: StaticAnalysisConfig = Field(default_factory=StaticAnalysisConfig)


class ResourceLimitsConfig(BaseModel):
    """Resource limits configuration."""

    max_total_duration_seconds: int = Field(
        default=1800,
        ge=60,
        le=86400,
        description="Maximum total duration for entire verification run",
    )
    max_memory_mb: int = Field(
        default=2048,
        ge=256,
        le=65536,
        description="Maximum memory usage in MB",
    )
    max_cpu_percent: int = Field(
        default=80,
        ge=10,
        le=100,
        description="Maximum CPU usage percentage",
    )
    temp_directory: str | None = Field(
        default=None, description="Directory for temporary files (default: system temp)"
    )


class OutputConfig(BaseModel):
    """Output configuration."""

    report_formats: list[str] = Field(
        default_factory=lambda: ["json", "markdown"],
        description="Report output formats",
        min_length=1,
    )
    report_directory: str = Field(default="./reports", description="Directory to write reports")
    include_artifacts: bool = Field(
        default=True, description="Whether to include reproduction artifacts in output"
    )
    log_level: str = Field(
        default="INFO",
        description="Logging verbosity",
    )

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        valid = {"DEBUG", "INFO", "WARNING", "ERROR"}
        if v.upper() not in valid:
            raise ValueError(f"log_level must be one of {valid}")
        return v.upper()

    @field_validator("report_formats")
    @classmethod
    def validate_report_formats(cls, v: list[str]) -> list[str]:
        valid = {"json", "markdown", "html"}
        for fmt in v:
            if fmt not in valid:
                raise ValueError(f"report_formats must be subset of {valid}")
        return v


class ExecutionApprovalConfig(BaseModel):
    """Execution approval configuration."""

    require_explicit_approval: bool = Field(
        default=True,
        description="Whether to require user confirmation before executing project code",
    )
    approval_timeout_seconds: int = Field(
        default=60,
        ge=10,
        le=3600,
        description="Timeout for approval prompt",
    )
    allow_unattended: bool = Field(
        default=False,
        description="Allow running without interactive approval (for CI)",
    )


class Config(BaseSettings):
    """Main NEXUS-AI configuration."""

    model_config = SettingsConfigDict(
        env_prefix="NEXUS_AI_",
        env_nested_delimiter="__",
        extra="ignore",
    )

    schema_version: str = Field(default="1.0.0", description="Configuration schema version")
    project: ProjectConfig = Field(default_factory=ProjectConfig)
    test_execution: TestExecutionConfig = Field(default_factory=TestExecutionConfig)
    verification: VerificationConfig = Field(default_factory=VerificationConfig)
    resource_limits: ResourceLimitsConfig = Field(default_factory=ResourceLimitsConfig)
    output: OutputConfig = Field(default_factory=OutputConfig)
    execution_approval: ExecutionApprovalConfig = Field(default_factory=ExecutionApprovalConfig)

    @classmethod
    def from_file(cls, path: Path) -> "Config":
        """Load configuration from a JSON file."""
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return cls(**data)

    def configuration_hash(self) -> str:
        """Compute SHA256 hash of the configuration for reproducibility."""
        # Use model_dump for consistent serialization, then json.dumps with sort_keys
        import json

        data = self.model_dump(mode="json")
        json_str = json.dumps(data, sort_keys=True)
        return hashlib.sha256(json_str.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for schema validation."""
        return self.model_dump(mode="json")


def load_config(config_path: Path | None = None) -> Config:
    """Load configuration from file or use defaults.

    Raises:
        FileNotFoundError: If ``config_path`` was given but does not exist.
            Silently falling back to defaults would hide a typo in --config
            and run the tool with settings the user did not ask for.
    """
    if config_path is None:
        return Config()
    if not config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")
    return Config.from_file(config_path)
