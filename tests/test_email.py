import smtplib
from email.message import EmailMessage

import pytest

from app.core.config import settings
from app.core.email import send_email


class FakeSMTP:
    calls: list = []

    def __init__(self, host: str, port: int, timeout: int) -> None:
        self.calls.append(("connect", host, port))

    def __enter__(self) -> "FakeSMTP":
        return self

    def __exit__(self, *_: object) -> None: ...

    def starttls(self, context: object) -> None:
        self.calls.append(("starttls",))

    def login(self, user: str, password: str) -> None:
        self.calls.append(("login", user, password))

    def send_message(self, message: EmailMessage) -> None:
        self.calls.append(("send", message["To"], message["Subject"], message.get_content()))


def test_sends_with_tls_before_login(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(FakeSMTP, "calls", [])
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_port", 587)
    monkeypatch.setattr(settings, "smtp_user", "crm")
    monkeypatch.setattr(settings, "smtp_password", "segredo")

    send_email("ana@example.com", "Assunto", "Olá")
    assert FakeSMTP.calls == [
        ("connect", "smtp.example.com", 587),
        ("starttls",),
        ("login", "crm", "segredo"),
        ("send", "ana@example.com", "Assunto", "Olá\n"),
    ]


def test_failure_is_logged_without_the_body(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def refuse(*_: object, **__: object) -> None:
        raise smtplib.SMTPServerDisconnected("token-secreto")

    monkeypatch.setattr(smtplib, "SMTP", refuse)
    for host in ("", "smtp.example.com"):
        caplog.clear()
        monkeypatch.setattr(settings, "smtp_host", host)
        send_email("ana@example.com", "Assunto", "token-secreto")
        assert "E-mail não enviado" in caplog.text, host
        assert "token-secreto" not in caplog.text, host
