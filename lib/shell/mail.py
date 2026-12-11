"""Send the few emails the shell needs: address checks and password resets.

backend "off": nothing is sent and addresses are trusted.
backend "outbox": messages are only written to the outbox table, for local use and tests.
backend "smtp": messages go to the SMTP server in the config; the user name and password come
from the environment (SMTP_USER, SMTP_PASSWORD), never from a file. The outbox then keeps the
subject only, so codes are not left lying in the database.
"""
import os
import smtplib
import sys
import time
from email.message import EmailMessage


def send(db, cfg, to, subject, body):
    mail = cfg.get("email", {})
    mode = mail.get("backend", "off")
    if mode == "off":
        return False
    sent = 0
    if mode == "smtp":
        message = EmailMessage()
        message["From"], message["To"], message["Subject"] = mail.get("from", "no-reply@localhost"), to, subject
        message.set_content(body)
        smtp = mail.get("smtp", {})
        try:
            with smtplib.SMTP(smtp.get("host", "localhost"), int(smtp.get("port", 587)), timeout=15) as server:
                if smtp.get("starttls", True):
                    server.starttls()
                if os.environ.get("SMTP_USER"):
                    server.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASSWORD", ""))
                server.send_message(message)
            sent = 1
        except (OSError, smtplib.SMTPException) as why:
            print(f"step=mail status=failed to={to} reason={type(why).__name__}", file=sys.stderr)
    db.execute("INSERT INTO outbox(at, to_addr, subject, body, sent) VALUES(?,?,?,?,?)", (time.time(), to, subject, body if mode == "outbox" else "", sent))
    return True


def on(cfg):
    return cfg.get("email", {}).get("backend", "off") != "off"
