from django.apps import AppConfig
from django.conf import settings
from django.core.checks import Error, register


class IdentityConfig(AppConfig):
    name = "apps.identity"


@register()
def identity_config(app_configs, **kwargs):
    if settings.P6_ENABLED:
        from .oidc import validate

        try:
            validate()
            if (
                settings.DEBUG
                or not settings.SESSION_COOKIE_SECURE
                or not settings.CSRF_COOKIE_SECURE
                or not settings.SESSION_COOKIE_HTTPONLY
                or settings.SESSION_COOKIE_SAMESITE != "Lax"
                or settings.SESSION_ENGINE != "django.contrib.sessions.backends.db"
            ):
                raise ValueError()
        except ValueError:
            return [
                Error(
                    "P6 requires HTTPS endpoints, credentials, server-side DB sessions, secure cookies and DEBUG=False.",
                    id="identity.E001",
                )
            ]
    return []
