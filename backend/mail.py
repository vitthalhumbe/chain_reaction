import os
import smtplib
import ssl
import time
from email.message import EmailMessage
from uuid import uuid4



def deliver(settings, email, purpose, token, minutes):
    message = EmailMessage()
    message["From"] = settings.mail_from or "accounts@localhost"
    message["To"] = email
    action = "Verify your email" if purpose == "verify" else "Reset your password"
    message["Subject"] = f"ChainReaction | {action}"
    message.set_content(
        f"{action} using the following code within {minutes} minutes.\n\n{token}\n\n"
        "If you did not request this, ignore this email. Never share the code."
    )
    if settings.smtp_host:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password.get_secret_value())
            smtp.send_message(message)
        return
    if settings.production:
        raise RuntimeError("Local email delivery disabled")
    settings.outbox.mkdir(mode=0o700, parents=True, exist_ok=True)
    for old in settings.outbox.glob("chainreaction-*.eml"):
        try:
            if old.stat().st_mtime < time.time() - 86400:
                old.unlink(missing_ok=True)
        except FileNotFoundError:
            continue
    path = settings.outbox / f"chainreaction-{time.time_ns()}-{uuid4().hex}.eml"
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
        file.write(message.as_bytes())
