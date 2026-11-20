import logging
from urllib.parse import quote

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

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
    expires = invitation.expires_at.strftime("%Y-%m-%d %H:%M UTC")
    send_mail(
        subject=f"You are invited to join {organization}",
        message=(
            f"You are invited to join {organization} as {role}.\n\n"
            f"Open this link to accept the invitation:\n{invitation_url(token)}\n\n"
            f"Sign in with this email address ({invitation.email}). "
            f"The link expires on {expires} and works only once.\n\n"
            "If you did not expect this invitation, you can ignore this email."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[invitation.email],
    )
