import smtplib
from typing import Dict, Any
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from app.config.settings import settings
from app.utils.logging import logger

_PLACEHOLDER_VALUES = {
    "your_email@example.com",
    "your_password",
    "your-email@example.com",
    "changeme",
    "example@example.com",
}


class EmailService:
    @staticmethod
    def _is_smtp_configured() -> bool:
        email = (settings.SMTP_EMAIL or "").strip()
        password = (settings.SMTP_PASSWORD or "").strip()
        if not email or not password:
            return False
        if email.lower() in _PLACEHOLDER_VALUES or password.lower() in _PLACEHOLDER_VALUES:
            return False
        return True

    @staticmethod
    def send_email(to_email: str, subject: str, html_body: str) -> Dict[str, Any]:
        if not EmailService._is_smtp_configured():
            logger.warning("SMTP credentials not configured or still using placeholder values. Skipping email send.")
            return {
                "sent": False,
                "code": "SMTP_NOT_CONFIGURED",
                "error": "Email delivery is not configured on the server.",
            }

        msg = MIMEMultipart()
        msg["From"] = settings.SMTP_EMAIL.strip()
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.attach(MIMEText(html_body, "html"))

        server = None
        try:
            host = (settings.SMTP_HOST or "smtp.gmail.com").strip()
            port = int(settings.SMTP_PORT or 587)
            timeout = int(settings.SMTP_TIMEOUT or 10)

            if settings.SMTP_USE_SSL or port == 465:
                server = smtplib.SMTP_SSL(host, port, timeout=timeout)
            else:
                server = smtplib.SMTP(host, port, timeout=timeout)
                if settings.SMTP_USE_TLS:
                    server.ehlo()
                    server.starttls()
                    server.ehlo()

            server.login(settings.SMTP_EMAIL.strip(), settings.SMTP_PASSWORD)
            server.sendmail(settings.SMTP_EMAIL.strip(), to_email, msg.as_string())
            logger.info(f"Successfully sent email to {to_email}")
            return {"sent": True, "code": "SENT", "error": None}

        except smtplib.SMTPAuthenticationError:
            logger.error(f"Failed to send email to {to_email}: SMTP authentication failed.")
            return {
                "sent": False,
                "code": "EMAIL_AUTH_FAILED",
                "error": "Email delivery failed due to SMTP authentication error.",
            }
        except smtplib.SMTPServerDisconnected as e:
            logger.error(f"Failed to send email to {to_email}: {e}")
            return {
                "sent": False,
                "code": "EMAIL_CONNECTION_CLOSED",
                "error": "Email server closed the connection unexpectedly.",
            }
        except (smtplib.SMTPConnectError, smtplib.SMTPException, TimeoutError, OSError) as e:
            logger.error(f"Failed to send email to {to_email}: {type(e).__name__}: {e}")
            return {
                "sent": False,
                "code": "EMAIL_DELIVERY_FAILED",
                "error": "Unable to deliver email through SMTP server.",
            }
        finally:
            if server is not None:
                try:
                    server.quit()
                except Exception:
                    pass

    @staticmethod
    def send_verification_email(to_email: str, verify_link: str) -> Dict[str, Any]:
        subject = "Verify your CampusPulse Account"
        html = f"""
        <html>
            <body style="font-family: Arial, sans-serif; padding: 20px;">
                <h2>Welcome to CampusPulse!</h2>
                <p>Please verify your email address by clicking the link below:</p>
                <a href="{verify_link}" style="display: inline-block; padding: 10px 20px; background-color: #6D28D9; color: white; text-decoration: none; border-radius: 5px;">Verify Email</a>
                <p>If you did not create this account, you can safely ignore this email.</p>
            </body>
        </html>
        """
        return EmailService.send_email(to_email, subject, html)

    @staticmethod
    def send_password_reset_email(to_email: str, reset_link: str) -> Dict[str, Any]:
        subject = "CampusPulse Password Reset Request"
        html = f"""
        <html>
            <body style="font-family: Arial, sans-serif; padding: 20px;">
                <h2>Password Reset Request</h2>
                <p>We received a request to reset your CampusPulse password. Click the link below to set a new password:</p>
                <a href="{reset_link}" style="display: inline-block; padding: 10px 20px; background-color: #6D28D9; color: white; text-decoration: none; border-radius: 5px;">Reset Password</a>
                <p>If you did not request a password reset, you can safely ignore this email.</p>
            </body>
        </html>
        """
        return EmailService.send_email(to_email, subject, html)

    @staticmethod
    def send_welcome_employee_email(to_email: str, name: str, password: str) -> Dict[str, Any]:
        subject = "Welcome to CampusPulse - Your Account Details"
        html = f"""
        <html>
            <body style="font-family: Arial, sans-serif; padding: 20px;">
                <h2>Welcome to CampusPulse, {name}!</h2>
                <p>An administrator has created an account for you.</p>
                <p><strong>Your login email:</strong> {to_email}</p>
                <p><strong>Your temporary password:</strong> {password}</p>
                <br>
                <p>Please log in and change your password as soon as possible.</p>
            </body>
        </html>
        """
        return EmailService.send_email(to_email, subject, html)
