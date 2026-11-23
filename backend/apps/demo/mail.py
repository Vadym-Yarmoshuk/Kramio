"""Mail backend for the public demo: anyone can type any address at checkout, so mail is
sent only to reserved example domains (RFC 2606); other recipients are dropped."""

import logging

from django.core.mail.backends.smtp import EmailBackend

logger = logging.getLogger(__name__)

ALLOWED_SUFFIXES = ("@example.com", "@example.org", "@example.net", ".test", ".example")


def allowed(address: str) -> bool:
    address = address.strip().lower().rstrip(">")
    return address.endswith(ALLOWED_SUFFIXES)


class DemoSafeEmailBackend(EmailBackend):
    def send_messages(self, email_messages):
        safe = []
        for message in email_messages:
            message.to = [a for a in message.to if allowed(a)]
            message.cc = [a for a in message.cc if allowed(a)]
            message.bcc = [a for a in message.bcc if allowed(a)]
            if message.recipients():
                safe.append(message)
            else:
                logger.info("Demo mode: dropped mail %r to a non-example address", message.subject)
        return super().send_messages(safe) if safe else 0
