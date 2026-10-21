import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from app.config.settings import settings
from app.utils.logging import logger

class EmailService:
    @staticmethod
    def send_email(to_email: str, subject: str, html_body: str):
        if not settings.SMTP_EMAIL or not settings.SMTP_PASSWORD:
            logger.warning("SMTP credentials not set. Skipping email send.")
            logger.info(f"Mock Email to {to_email} | Subject: {subject} | Body: {html_body}")
            return

        try:
            msg = MIMEMultipart()
            msg['From'] = settings.SMTP_EMAIL
            msg['To'] = to_email
            msg['Subject'] = subject

            msg.attach(MIMEText(html_body, 'html'))

            # Standard Gmail SMTP configuration
            server = smtplib.SMTP('smtp.gmail.com', 587)
            server.starttls()
            server.login(settings.SMTP_EMAIL, settings.SMTP_PASSWORD)
            text = msg.as_string()
            server.sendmail(settings.SMTP_EMAIL, to_email, text)
            server.quit()
            
            logger.info(f"Successfully sent email to {to_email}")
        except Exception as e:
            logger.error(f"Failed to send email to {to_email}: {str(e)}")

    @staticmethod
    def send_verification_email(to_email: str, verify_link: str):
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
        EmailService.send_email(to_email, subject, html)

    @staticmethod
    def send_password_reset_email(to_email: str, reset_link: str):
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
        EmailService.send_email(to_email, subject, html)
    @staticmethod
    def send_welcome_employee_email(to_email: str, name: str, password: str):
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
        EmailService.send_email(to_email, subject, html)
