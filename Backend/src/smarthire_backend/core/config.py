from functools import lru_cache
import ipaddress
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator

from pydantic_settings import BaseSettings, SettingsConfigDict

JWT_SECRET_MINIMUM_BYTES = 32


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or Backend/.env."""

    model_config = SettingsConfigDict(
        env_prefix="SMARTHIRE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["development", "production"] = "development"
    cors_origins: list[str] = ["http://localhost:5173"]
    mysql_host: str | None = None
    mysql_port: int = 3306
    mysql_database: str | None = None
    mysql_user: str | None = None
    mysql_password: SecretStr | None = None
    jwt_secret_key: SecretStr | None = None
    access_token_expire_minutes: int = Field(default=30, gt=0, le=1440)
    api_docs_enabled: bool = True
    # 512 KiB is above the worst-case JSON escaping of a 50,000-character field.
    api_request_body_limit_bytes: int = Field(default=1_048_576, ge=512 * 1_024)
    resume_staging_ttl_seconds: int = Field(default=24 * 60 * 60, ge=60 * 60)
    rate_limit_max_entries: int = Field(default=50_000, ge=100)
    rate_limit_registration_requests: int = Field(default=5, ge=1)
    rate_limit_registration_window_seconds: int = Field(default=900, ge=1)
    rate_limit_login_ip_requests: int = Field(default=10, ge=1)
    rate_limit_login_ip_window_seconds: int = Field(default=900, ge=1)
    rate_limit_login_account_requests: int = Field(default=10, ge=1)
    rate_limit_login_account_window_seconds: int = Field(default=900, ge=1)
    rate_limit_resume_upload_requests: int = Field(default=10, ge=1)
    rate_limit_resume_upload_window_seconds: int = Field(default=3600, ge=1)
    rate_limit_job_description_create_requests: int = Field(default=20, ge=1)
    rate_limit_job_description_create_window_seconds: int = Field(default=3600, ge=1)
    rate_limit_analysis_create_requests: int = Field(default=20, ge=1)
    rate_limit_analysis_create_window_seconds: int = Field(default=3600, ge=1)
    rate_limit_password_update_requests: int = Field(default=5, ge=1)
    rate_limit_password_update_window_seconds: int = Field(default=900, ge=1)

    @model_validator(mode="after")
    def validate_production_configuration(self) -> "Settings":
        """Reject incomplete or unsafe production settings before app startup."""
        if self.environment != "production":
            return self

        errors: list[str] = []
        secret = (
            self.jwt_secret_key.get_secret_value()
            if self.jwt_secret_key is not None
            else None
        )
        if secret is None or not secret:
            errors.append("SMARTHIRE_JWT_SECRET_KEY must be set in production")
        elif len(secret.encode("utf-8")) < JWT_SECRET_MINIMUM_BYTES:
            errors.append(
                "SMARTHIRE_JWT_SECRET_KEY must contain at least 32 UTF-8 bytes"
            )

        missing_database_settings = []
        for name, value in (
            ("SMARTHIRE_MYSQL_HOST", self.mysql_host),
            ("SMARTHIRE_MYSQL_DATABASE", self.mysql_database),
            ("SMARTHIRE_MYSQL_USER", self.mysql_user),
        ):
            if value is None or not value.strip():
                missing_database_settings.append(name)
        if self.mysql_password is None or not self.mysql_password.get_secret_value():
            missing_database_settings.append("SMARTHIRE_MYSQL_PASSWORD")
        if missing_database_settings:
            errors.append(
                "Required production database settings are missing: "
                + ", ".join(missing_database_settings)
            )

        if "cors_origins" not in self.model_fields_set or not self.cors_origins:
            errors.append(
                "SMARTHIRE_CORS_ORIGINS must be explicitly set to production origins"
            )
        else:
            for origin in self.cors_origins:
                if "*" in origin:
                    errors.append("SMARTHIRE_CORS_ORIGINS must not contain wildcards")
                    break
                try:
                    parsed = urlsplit(origin)
                    hostname = (parsed.hostname or "").lower().rstrip(".")
                    is_local_hostname = hostname == "localhost" or hostname.endswith(
                        ".localhost"
                    )
                    try:
                        address = ipaddress.ip_address(hostname)
                        is_loopback = address.is_loopback
                        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
                            is_loopback = is_loopback or address.ipv4_mapped.is_loopback
                    except ValueError:
                        is_loopback = False

                    if parsed.scheme.lower() != "https":
                        errors.append(
                            "Every production CORS origin must use HTTPS"
                        )
                        break
                    if is_local_hostname or is_loopback:
                        errors.append(
                            "SMARTHIRE_CORS_ORIGINS must not contain localhost or loopback addresses"
                        )
                        break
                    if (
                        not parsed.netloc
                        or parsed.username is not None
                        or parsed.password is not None
                        or parsed.path
                        or parsed.query
                        or parsed.fragment
                        or origin != origin.strip()
                    ):
                        errors.append(
                            "Each SMARTHIRE_CORS_ORIGINS entry must be an exact HTTPS origin"
                        )
                        break
                    # Accessing .port validates malformed or out-of-range ports.
                    _ = parsed.port
                except ValueError:
                    errors.append(
                        "Each SMARTHIRE_CORS_ORIGINS entry must be a valid HTTPS origin"
                    )
                    break

        if "api_docs_enabled" not in self.model_fields_set or self.api_docs_enabled:
            errors.append(
                "SMARTHIRE_API_DOCS_ENABLED must be explicitly set to false in production"
            )

        if errors:
            raise ValueError("Invalid production configuration: " + "; ".join(errors))
        return self


@lru_cache
def get_settings() -> Settings:
    """Return a cached settings instance for application startup."""

    return Settings()
