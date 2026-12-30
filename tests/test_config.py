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


# fora do formato do Origin, a API subiria e recusaria toda gravação do navegador
def test_app_url_is_written_like_an_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    for url in (
        "",
        "crm.sayhi.com.br",
        "https://crm.sayhi.com.br/",
        "https://sayhi.com.br/crm",
        "https://CRM.sayhi.com.br",
    ):
        monkeypatch.setenv("APP_URL", url)
        with pytest.raises(ValidationError, match="app_url"):
            Settings(_env_file=None)

    monkeypatch.setenv("APP_URL", "https://crm.sayhi.com.br")
    assert Settings(_env_file=None).app_url == "https://crm.sayhi.com.br"
