import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger(__name__)


# Roda depois da resposta (BackgroundTasks): falha vai para o log, sem o corpo, que leva o token.
# shortcut: segura uma das 15 vagas do banco até enviar, tirar do pedido antes do primeiro deploy.
def send_email(to: str, subject: str, body: str) -> None:
    if not settings.smtp_host:
        logger.error("E-mail não enviado: SMTP_HOST não configurado")
        return
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            if settings.smtp_user:
                smtp.starttls(context=ssl.create_default_context())
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)
    except OSError as error:  # SMTPException é OSError
        logger.error("E-mail não enviado: %s", type(error).__name__)
