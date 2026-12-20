import base64
import hashlib
import secrets
import time
from datetime import timedelta
from urllib.parse import quote_plus, urlencode, urlsplit

import jwt
import requests
from django.conf import settings
from django.utils import timezone

from .models import Attempt
from .services import identifier


def validate():
    c = settings.P6
    for name in ["ISSUER", "AUTHORIZE", "TOKEN", "JWKS", "CALLBACK"] + (
        ["BANK_URL"] if settings.P6_BANK else []
    ):
        u = urlsplit(c[name])
        if u.port not in (None, 443):
            raise ValueError(name)
        if (
            u.scheme != "https"
            or not u.hostname
            or u.username is not None
            or u.fragment
            or u.query
            or not c[name].isascii()
            or any(ch.isspace() or ch == "\\" for ch in c[name])
        ):
            raise ValueError(name)
    if (
        len(c["ISSUER"]) > 255
        or urlsplit(c["CALLBACK"]).path != "/identity/callback/"
        or not c["CLIENT"]
        or not c["SECRET"]
    ):
        raise ValueError("config")
    if settings.P6_BANK and (not (c["BANK_SECRET"] and c["BANK_ISSUER"])
                             or urlsplit(c["BANK_URL"]).path not in ("", "/")):
        raise ValueError("bank")
    return c


def digest(s):
    return hashlib.sha256(s.encode()).digest()


def start(request, signup):
    c = validate()
    state, nonce, v = [secrets.token_urlsafe(48) for _ in range(3)]
    request.session.cycle_key()
    request.session["p6_flow"] = [state, nonce, v, signup, c["ISSUER"], c["CLIENT"]]
    now = timezone.now()
    Attempt.objects.filter(expires__lte=now).delete()
    Attempt.objects.create(
        digest=digest(state).hex(), expires=now + timedelta(minutes=5)
    )
    params = dict(
        client_id=c["CLIENT"],
        redirect_uri=c["CALLBACK"],
        response_type="code",
        scope="openid",
        state=state,
        nonce=nonce,
        code_challenge_method="S256",
        code_challenge=base64.urlsafe_b64encode(digest(v)).decode().rstrip("="),
    )
    if signup:
        params["prompt"] = "create"
    return c["AUTHORIZE"] + "?" + urlencode(params)


def fetch(url, **kwargs):
    r = requests.request(
        "POST" if kwargs else "GET",
        url,
        timeout=(3, 5),
        allow_redirects=False,
        **kwargs,
    )
    if r.status_code != 200:
        raise ValueError("provider")
    return r.json()


def finish(request):
    c = validate()
    state, nonce, v, signup, iss, client = request.session.pop("p6_flow", ())
    q = request.GET
    if (
        request.build_absolute_uri(request.path) != c["CALLBACK"]
        or any(len(q.getlist(k)) != 1 for k in q)
        or "error" in q
        or not q.get("code")
        or not secrets.compare_digest(
            state, q.get("state", "").encode().decode("ascii")
        )
        or iss != c["ISSUER"]
        or client != c["CLIENT"]
        or q.get("iss", iss) != iss
    ):
        raise ValueError("flow")
    if not Attempt.objects.filter(
        pk=digest(state).hex(), expires__gt=timezone.now()
    ).delete()[0]:
        raise ValueError("expired")
    token = fetch(
        c["TOKEN"],
        auth=(quote_plus(client), quote_plus(c["SECRET"])),
        data=dict(
            grant_type="authorization_code",
            code=q["code"],
            code_verifier=v,
            redirect_uri=c["CALLBACK"],
        ),
    )["id_token"]
    h = jwt.get_unverified_header(token)
    kid = h["kid"]
    if not isinstance(kid, str) or not kid or h["alg"] != "RS256" or h.get("crit"):
        raise ValueError("header")
    (key,) = [
        k
        for k in fetch(c["JWKS"])["keys"]
        if k.get("kid") == kid
        and k.get("kty") == "RSA"
        and k.get("use", "sig") == "sig"
        and k.get("alg", "RS256") == "RS256"
    ]
    public = jwt.PyJWK.from_dict(key).key
    if public.key_size < 2048:
        raise ValueError("key")
    claims = jwt.decode(
        token,
        public,
        algorithms=["RS256"],
        issuer=iss,
        audience=client,
        options={
            "require": ["exp", "iat", "nonce", "sub", "iss", "aud"],
            "strict_aud": True,
        },
    )
    if (
        claims["iss"] != iss
        or claims.get("azp", client) != client
        or claims["nonce"] != nonce
        or type(claims["iat"]) != int
        or claims["iat"] < time.time() - 300
        or type(claims["exp"]) != int
    ):
        raise ValueError("claims")
    identifier(iss, claims["sub"])
    return claims["sub"], signup
