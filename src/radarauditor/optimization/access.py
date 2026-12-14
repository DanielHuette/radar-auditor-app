import httpx

from radarauditor.collectors.google_auth import load_grant
from radarauditor.db.models import CustomerAccess
from radarauditor.db.repositories import Repositories
from radarauditor.errors import AuthorizationError
from radarauditor.integrations.wordpress import WordPressClient

NO_PROFILE_ACCESS = "Kein Zugriff auf das Unternehmensprofil"
NO_WORDPRESS_ACCESS = "Kein Zugang zu WordPress hinterlegt"


def wordpress_client(
    access: CustomerAccess | None,
    repositories: Repositories,
    transport: httpx.AsyncBaseTransport | None = None,
) -> WordPressClient | None:
    if access is None or not access.wordpress_url or not access.wordpress_user:
        return None
    password = repositories.wordpress_password(access.customer_id)
    if password is None:
        return None
    return WordPressClient(access.wordpress_url, access.wordpress_user, password, transport)


def profile_location(access: CustomerAccess | None, repositories: Repositories) -> str | None:
    if access is None or not access.google_business_profile_granted:
        return None
    if not access.google_location_name:
        return None
    try:
        grant = load_grant(repositories)
    except AuthorizationError:
        return None
    return access.google_location_name if grant is not None else None
