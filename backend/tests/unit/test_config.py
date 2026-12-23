"""Production must not start with credentials that are published in this repository."""

import pytest
from app.core.config import DEV_JWT_SECRET, Settings
from pydantic import ValidationError


def _settings(**values) -> Settings:
    return Settings(_env_file=None, **values)


@pytest.mark.parametrize(
    "secret",
    [
        DEV_JWT_SECRET,
        "dev_secret_key_please_change_in_production_to_a_long_random_string",  # .env.example
        "short",
    ],
)
def test_production_rejects_known_or_short_jwt_secrets(secret):
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        _settings(environment="production", jwt_secret_key=secret)
    assert _settings(environment="development", jwt_secret_key=secret)


def test_production_rejects_default_object_storage_credentials():
    production = {"environment": "production", "jwt_secret_key": "k" * 40}
    assert _settings(**production, storage_type="local").is_production
    with pytest.raises(ValidationError, match="MinIO"):
        _settings(**production, storage_type="s3")
