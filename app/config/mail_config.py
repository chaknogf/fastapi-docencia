# app/config/mail_config.py
from fastapi_mail import ConnectionConfig
import os
from dotenv import load_dotenv

load_dotenv(override=True)


def _env_bool(*keys: str, default: bool) -> bool:
    for key in keys:
        val = os.getenv(key)
        if val is not None:
            return val.strip().lower() in ("1", "true", "yes", "on")
    return default


conf = ConnectionConfig(
    MAIL_USERNAME=os.getenv("MAIL_USERNAME"),
    # Las contraseñas de aplicación de Google suelen copiarse con espacios; se eliminan.
    MAIL_PASSWORD=(os.getenv("MAIL_PASSWORD") or "").replace(" ", ""),
    MAIL_FROM=os.getenv("MAIL_FROM", "ticshosptecpan@gmail.com"),
    MAIL_FROM_NAME=os.getenv("MAIL_FROM_NAME", "Hospital Tecpán"),
    MAIL_PORT=int(os.getenv("MAIL_PORT", "587")),
    MAIL_SERVER=os.getenv("MAIL_SERVER", "smtp.gmail.com"),
    MAIL_STARTTLS=_env_bool("MAIL_STARTTLS", "MAIL_TLS", default=True),
    MAIL_SSL_TLS=_env_bool("MAIL_SSL_TLS", "MAIL_SSL", default=False),
    USE_CREDENTIALS=_env_bool("USE_CREDENTIALS", default=True),
    VALIDATE_CERTS=_env_bool("VALIDATE_CERTS", default=True),
)