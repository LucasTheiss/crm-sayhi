import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_jwt_secret_is_required_and_long(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JWT_SECRET")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)

    for secret in ("", "dev-only-change-me"):
        monkeypatch.setenv("JWT_SECRET", secret)
        with pytest.raises(ValidationError) as error:
            Settings(_env_file=None)
        assert secret == "" or secret not in str(error.value)

    monkeypatch.setenv("JWT_SECRET", "x" * 32)
    assert Settings(_env_file=None).jwt_secret == "x" * 32
