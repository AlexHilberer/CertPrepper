import logging

from django.conf import settings

logger = logging.getLogger(__name__)
_warned = set()


def warn_once(key, message):
    if key not in _warned:
        _warned.add(key)
        logger.warning(message)


def promotes_to_admin(oid, email):
    """True when the sign-in is on the admin list: by object id when `ENTRA_ADMIN_OIDS` is set (it then
    ignores emails), else by the weaker, mutable email address.
    """
    if settings.ENTRA_ADMIN_OIDS:
        if settings.ENTRA_ADMIN_EMAILS:
            warn_once("emails-ignored", "ENTRA_ADMIN_EMAILS is ignored because ENTRA_ADMIN_OIDS is set.")
        return oid.lower() in settings.ENTRA_ADMIN_OIDS
    if settings.ENTRA_ADMIN_EMAILS:
        warn_once(
            "by-email", "Admin promotion by ENTRA_ADMIN_EMAILS is weaker than ENTRA_ADMIN_OIDS: emails can change."
        )
    return bool(email) and email in settings.ENTRA_ADMIN_EMAILS
