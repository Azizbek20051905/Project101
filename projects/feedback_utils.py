"""
feedback_utils.py
-----------------
Notification helpers for the Feedback system.

ℹ️  EMAIL: Set these in settings.py to enable:
    EMAIL_BACKEND   = 'django.core.mail.backends.smtp.EmailBackend'
    EMAIL_HOST      = 'smtp.gmail.com'
    EMAIL_PORT      = 587
    EMAIL_USE_TLS   = True
    EMAIL_HOST_USER     = 'your@gmail.com'
    EMAIL_HOST_PASSWORD = 'your-app-password'   # Gmail App Password (not your login pwd)
    DEFAULT_FROM_EMAIL  = EMAIL_HOST_USER
    FEEDBACK_EMAIL_TO   = 'your@gmail.com'

ℹ️  TELEGRAM: Set these in settings.py to enable:
    TELEGRAM_CHAT_ID   = '-100...'
"""

import logging
import requests

from django.conf import settings
from django.core.mail import EmailMessage

logger = logging.getLogger(__name__)

# ── Stars helper ──────────────────────────────────────────────────────
def _stars(n):
    """Return '★★★☆☆' style string for rating n (1-5)."""
    if not n:
        return 'Not rated'
    return '★' * n + '☆' * (5 - n)


# ── Email ─────────────────────────────────────────────────────────────
def send_feedback_email(feedback):
    """
    Send feedback notification to FEEDBACK_EMAIL_TO.
    Silently skipped if EMAIL_HOST_USER is not configured in settings.
    """
    recipient = getattr(settings, 'FEEDBACK_EMAIL_TO', None)
    host_user  = getattr(settings, 'EMAIL_HOST_USER', None)
    if not recipient or not host_user:
        logger.debug('Feedback email skipped — EMAIL_HOST_USER not configured.')
        return

    category = feedback.get_category_display()
    rating   = _stars(feedback.rating)
    subject  = f'[Project101 Feedback] {category} from {feedback.name}'

    body = f"""\
New feedback received on Project101
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
From    : {feedback.name}
Email   : {feedback.email}
Category: {category}
Rating  : {rating}
Date    : {feedback.created_at.strftime('%Y-%m-%d %H:%M UTC')}

── Message ──────────────────────────
{feedback.message}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Feedback #ID: {feedback.pk}
"""

    try:
        msg = EmailMessage(
            subject=subject,
            body=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient],
        )
        # Attach screenshot if present
        if feedback.screenshot:
            try:
                feedback.screenshot.open('rb')
                msg.attach(
                    feedback.screenshot.name.split('/')[-1],
                    feedback.screenshot.read(),
                    'image/png',
                )
                feedback.screenshot.close()
            except Exception as attach_err:
                logger.warning('Could not attach screenshot: %s', attach_err)
        msg.send(fail_silently=False)
        logger.info('Feedback email sent for #%s', feedback.pk)
    except Exception as e:
        logger.error('Failed to send feedback email: %s', e)


# ── Telegram ──────────────────────────────────────────────────────────
def send_feedback_telegram(feedback):
    """
    Send feedback notification to a Telegram chat via Bot API.
    Silently skipped if TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not configured.
    """
    token   = getattr(settings, 'TELEGRAM_BOT_TOKEN', None)
    chat_id = getattr(settings, 'TELEGRAM_CHAT_ID', None)
    if not token or not chat_id:
        logger.debug('Telegram notification skipped — not configured.')
        return

    category = feedback.get_category_display()
    rating   = _stars(feedback.rating)

    text = (
        f"<b>📬 New Feedback — Project101</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>Name:</b> {feedback.name}\n"
        f"📧 <b>Email:</b> {feedback.email}\n"
        f"🏷 <b>Category:</b> {category}\n"
        f"⭐ <b>Rating:</b> {rating}\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"💬 <b>Message:</b>\n{feedback.message[:800]}"
    )

    try:
        if feedback.screenshot:
            url = f'https://api.telegram.org/bot{token}/sendPhoto'
            feedback.screenshot.open('rb')
            try:
                files = {'photo': (feedback.screenshot.name, feedback.screenshot, 'image/png')}
                data = {
                    'chat_id':    chat_id,
                    'caption':    text,
                    'parse_mode': 'HTML',
                }
                resp = requests.post(url, data=data, files=files, timeout=15)
            finally:
                feedback.screenshot.close()
        else:
            url = f'https://api.telegram.org/bot{token}/sendMessage'
            data = {
                'chat_id':    chat_id,
                'text':       text,
                'parse_mode': 'HTML',
            }
            resp = requests.post(url, data=data, timeout=15)

        result = resp.json()
        if not result.get('ok'):
            logger.error('Telegram API error: %s', result)
        else:
            logger.info('Telegram notification sent for Feedback #%s', feedback.pk)
    except Exception as e:
        logger.error('Failed to send Telegram notification: %s', e)
