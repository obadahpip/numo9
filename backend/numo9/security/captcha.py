"""CAPTCHA verifiers (Q-02-T03): Cloudflare Turnstile and hCaptcha.

Both providers take the widget's token and the server's secret at a ``siteverify`` endpoint and
answer ``{"success": true|false, …}``. Choose one with ``NUMO9_CAPTCHA_VERIFIER``:

    NUMO9_CAPTCHA_VERIFIER=numo9.security.captcha.turnstile   # or …captcha.hcaptcha
    NUMO9_CAPTCHA_SECRET=<the provider's secret key>

The same verifier serves the login CAPTCHA hook (S-03-T07, ``bruteforce.captcha_ok``) and the
website's lead forms (Q-02). A verifier returns ``False`` for an empty token, a refused token or a
provider error — never raises for the provider's answer; a network failure raises and the caller
counts it as "not verified" (``bruteforce.captcha_ok`` logs it). The remote IP is sent when known
(the providers use it as a signal); nothing else about the visitor is sent.
"""

from __future__ import annotations

import logging

import requests
from django.conf import settings

logger = logging.getLogger("numo9.security.captcha")

TURNSTILE_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
HCAPTCHA_URL = "https://api.hcaptcha.com/siteverify"


def _siteverify(url: str, token: str, remote_ip: str | None) -> bool:
    secret = str(getattr(settings, "NUMO9_CAPTCHA_SECRET", "") or "")
    if not token or not secret:
        return False
    data = {"secret": secret, "response": token}
    if remote_ip:
        data["remoteip"] = remote_ip
    timeout = float(getattr(settings, "NUMO9_CAPTCHA_TIMEOUT_SECONDS", 5))
    response = requests.post(url, data=data, timeout=timeout)
    if response.status_code != 200:
        logger.warning("captcha.provider_status", extra={"status": response.status_code})
        return False
    try:
        body = response.json()
    except ValueError:
        return False
    success = isinstance(body, dict) and body.get("success") is True
    if not success:
        codes = body.get("error-codes") if isinstance(body, dict) else None
        logger.info("captcha.refused", extra={"codes": codes})
    return success


def turnstile(token: str, remote_ip: str | None) -> bool:
    """Verify a Cloudflare Turnstile token."""
    return _siteverify(TURNSTILE_URL, token, remote_ip)


def hcaptcha(token: str, remote_ip: str | None) -> bool:
    """Verify an hCaptcha token."""
    return _siteverify(HCAPTCHA_URL, token, remote_ip)
