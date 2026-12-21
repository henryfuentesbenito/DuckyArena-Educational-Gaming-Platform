import logging

import jwt
import requests
from django.conf import settings
from django.contrib.auth import login
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_GET, require_POST

from . import oidc
from .models import ExternalIdentity
from .services import provision, resolve


logger = logging.getLogger(__name__)


def context(request):
    return {
        "p7_external": settings.P7_EXTERNAL,
        "p6_login": settings.P6_ENABLED,
        "p6_signup": settings.P6_ENABLED and settings.P6_SIGNUP,
    }


def denied():
    return HttpResponse(
        "No se pudo validar la cuenta. Vuelve al acceso local o solicita revisión de tu identidad.",
        status=403,
        headers={"Referrer-Policy": "no-referrer"},
    )


@never_cache
@require_POST
def start(request):
    signup = request.POST.get("signup") == "1"
    if not settings.P6_ENABLED or (signup and not settings.P6_SIGNUP):
        raise Http404
    if request.user.is_authenticated:
        return denied()
    try:
        return redirect(oidc.start(request, signup))
    except ValueError:
        return denied()


@never_cache
@require_GET
@sensitive_variables()
def callback(request):
    if not settings.P6_ENABLED:
        raise Http404
    if request.user.is_authenticated:
        return denied()
    try:
        # Never expose provider responses, tokens or library diagnostics to the browser.
        subject, signup = oidc.finish(request)
        identity = resolve(subject, signup)
    except (jwt.PyJWTError, ValueError, KeyError, TypeError):
        logger.warning("P6 authentication rejected")
        return denied()
    except (requests.RequestException, OSError):
        logger.warning("P6 provider unavailable")
        return denied()
    except Exception:
        logger.error("P6 unexpected authentication failure")
        return denied()
    login(request, identity.user, backend="django.contrib.auth.backends.ModelBackend")
    request.session.set_expiry(3600)
    provision(identity)
    response = redirect("/identity/status/")
    response["Referrer-Policy"] = "no-referrer"
    return response


@never_cache
@require_GET
def status(request):
    if not settings.P6_ENABLED or not request.user.is_authenticated:
        raise Http404
    i = ExternalIdentity.objects.filter(
        user=request.user, issuer=settings.P6["ISSUER"]
    ).first()
    if not i:
        raise Http404
    return render(
        request, "identity/status.html", {"ready": i.ready, "bank": settings.P6_BANK}
    )
