import logging
from urllib.parse import quote

from django.conf import settings
from django.utils import timezone

from backend.apps.emails import message as email
from backend.apps.emails.message import Button, Note, Paragraph
from backend.apps.emails.texts import moment, text
from backend.apps.events.registry import NOTIFICATIONS_QUEUE, subscribe
from backend.apps.organizations.models import Invitation, Membership

logger = logging.getLogger(__name__)

INVITATION_CREATED = "organization.invitation.created"


def invitation_url(token):
    return f"{settings.APP_BASE_URL}/#invite={quote(token, safe='')}"


def _single_line(value):
    return " ".join(str(value).split())


@subscribe(
    INVITATION_CREATED,
    name="notifications.send_invitation_email",
    queue=NOTIFICATIONS_QUEUE,
)
def send_invitation_email(event):
    token = (event.sensitive_payload or {}).get("token")
    if not token:
        logger.info("Invitation event %s has no token left; nothing to send.", event.id)
        return
    invitation = (
        Invitation.objects.select_related("organization")
        .filter(
            pk=event.aggregate_id,
            accepted_at__isnull=True,
            revoked_at__isnull=True,
            expires_at__gt=timezone.now(),
        )
        .first()
    )
    if invitation is None:
        logger.info("Invitation %s is no longer pending; email skipped.", event.aggregate_id)
        return

    organization = _single_line(invitation.organization.name)
    role = Membership.Role(invitation.role).label
    brand = email.platform_brand()
    lang = brand.language
    expires = f"{moment(invitation.expires_at, lang)} UTC"
    email.send(
        brand,
        to=[invitation.email],
        subject=text(lang, "invitation.subject", organization=organization),
        blocks=[
            Paragraph(text(lang, "invitation.body", organization=organization, role=role)),
            Button(text(lang, "invitation.accept"), invitation_url(token)),
            Note(text(lang, "invitation.note", email=invitation.email, expires=expires)),
        ],
    )
