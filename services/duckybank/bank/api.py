import base64, hashlib, hmac, json, re, secrets, time, uuid
from django.conf import settings
from django.db import DatabaseError, transaction, connection
from django.http import JsonResponse
from django.urls import path
from .models import Wallet, Transaction, Token, Bucket, Rejection


class Error(Exception):
    pass


def require(ok, code=400, msg="invalid_request"):
    if not ok:
        raise Error(code, msg)


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


@transaction.atomic
def limit(name, n):
    minute = int(time.time()) // 60
    bucket, _ = Bucket.objects.select_for_update().get_or_create(
        name=name, defaults={"minute": minute}
    )
    if bucket.minute != minute:
        bucket.minute, bucket.hits = minute, 0
    require(bucket.hits < n, 429, "rate_limit")
    bucket.hits += 1
    bucket.save()


def token(r):
    require(
        r.method == "POST" and r.content_type == "application/x-www-form-urlencoded"
    )
    limit("auth:" + r.META.get("REMOTE_ADDR", ""), 60)
    auth = r.headers.get("Authorization", "")
    require(auth.startswith("Basic "), 401, "invalid_client")
    try:
        issuer, secret = base64.b64decode(auth[6:], validate=True).decode().split(":", 1)
    except (ValueError, UnicodeError):
        raise Error(401, "invalid_client")
    config = settings.CLIENTS.get(issuer)
    require(
        config
        and issuer != "legacy"
        and any(
            len(x) >= 32 and hmac.compare_digest(x.encode(), secret.encode())
            for x in config["secrets"]
        ),
        401,
        "invalid_client",
    )
    require(
        r.POST.get("grant_type") == "client_credentials", 400, "unsupported_grant_type"
    )
    scopes = r.POST.get("scope", " ".join(config["scopes"])).split()
    require(scopes and set(scopes) <= set(config["scopes"]), 400, "invalid_scope")
    raw = secrets.token_urlsafe(40)
    now = int(time.time())
    Token.objects.filter(expires__lte=now).delete()
    Token.objects.create(
        digest=digest(raw), issuer=issuer, scopes=scopes, expires=now + 300
    )
    return dict(
        access_token=raw, token_type="Bearer", expires_in=300, scope=" ".join(scopes)
    )


def valid(s):
    return isinstance(s, str) and re.fullmatch("[A-Za-z0-9_-][A-Za-z0-9_.:-]{0,127}", s)


def receipt(t):
    return dict(
        operation_id=str(t.operation_id),
        status="applied",
        balance_after=t.balance_after,
        amount=abs(t.amount),
        currency="DC",
        request=t.payload,
    )


@transaction.atomic
def post(issuer, p):
    # Serialize identical keys, including requests targeting different wallets.
    with connection.cursor() as c:
        c.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
            [json.dumps([issuer, p["idempotency_key"]])],
        )
    rejected = Rejection.objects.filter(issuer=issuer, key=p["idempotency_key"]).first()
    if rejected:
        require(rejected.payload == p, 409, "key_conflict")
        return rejected.result
    old = Transaction.objects.filter(issuer=issuer, key=p["idempotency_key"]).first()
    if old:
        require(old.payload == p, 409, "key_conflict")
        return receipt(old)
    w = Wallet.objects.select_for_update().get(global_subject=p["subject"])
    amount = p["amount"]
    original = None
    if p["kind"] == "debit":
        amount = -amount
    if p["kind"] == "reversal":
        original = Transaction.objects.get(
            wallet=w, issuer=issuer, operation_id=uuid.UUID(p["reference"])
        )
        require(
            original.amount == -amount
            and not Transaction.objects.filter(reversal_of=original).exists(),
            409,
            "invalid_reversal",
        )
    w.available_balance += amount
    if not 0 <= w.available_balance < 2**63:
        result = dict(
            status="rejected",
            error="insufficient_balance"
            if w.available_balance < 0
            else "balance_limit",
            request=p,
        )
        Rejection.objects.create(
            issuer=issuer, key=p["idempotency_key"], payload=p, result=result
        )
        return result
    w.save()
    return receipt(
        Transaction.objects.create(
            wallet=w,
            issuer=issuer,
            key=p["idempotency_key"],
            payload=p,
            amount=amount,
            balance_after=w.available_balance,
            reversal_of=original,
        )
    )


def route(r, action, subject=None, key=None, oid=None):
    if action == "token":
        return token(r)
    auth = r.headers.get("Authorization", "")
    t = (
        Token.objects.filter(pk=digest(auth[7:]), expires__gt=int(time.time())).first()
        if auth.startswith("Bearer ")
        else None
    )
    require(t and t.issuer in settings.CLIENTS, 401, "invalid_token")
    cfg = settings.CLIENTS[t.issuer]
    limit("api:" + t.issuer, cfg.get("rpm", 120))

    def allow(scope):
        require(scope in t.scopes and scope in cfg["scopes"], 403, "forbidden")

    def own(s):
        require(valid(s))
        require(s in cfg["subjects"], 403, "forbidden")

    if action == "write":
        require(
            r.method == "POST"
            and r.content_type == "application/json"
            and len(r.body) < 8192
        )
        p = json.loads(r.body)
        require(
            isinstance(p, dict)
            and set(p)
            == set("subject kind amount source reference idempotency_key".split())
        )
        require(
            type(p["amount"]) is int
            and 0 < p["amount"] < 2**63
            and all(valid(v) for k, v in p.items() if k != "amount")
        )
        require(p["kind"] in ("credit", "debit", "reversal"))
        allow(p["kind"])
        own(p["subject"])
        return post(t.issuer, p)
    require(r.method == ("PUT" if action == "create" else "GET"), 405, "method")
    allow("provision" if action == "create" else "read")
    if action == "lookup":
        if key:
            rejected = Rejection.objects.filter(issuer=t.issuer, key=key).first()
            if rejected:
                own(rejected.payload["subject"])
                return rejected.result
        obj = Transaction.objects.get(
            issuer=t.issuer, **({"key": key} if key else {"operation_id": oid})
        )
        own(obj.wallet.global_subject)
        return receipt(obj)
    if action == "issuer_history":
        cursor = int(r.GET.get("cursor", 2**63 - 1))
        require(0 < cursor < 2**63)
        rows = list(Transaction.objects.filter(issuer=t.issuer, id__lt=cursor).order_by("-id")[:51])
        # Do not silently hide historical movements when access was revoked.
        for obj in rows[:50]:
            own(obj.wallet.global_subject)
        return dict(items=[receipt(i) for i in rows[:50]],
                    next_cursor=rows[49].id if len(rows) > 50 else None)
    own(subject)
    if action == "create":
        Wallet.objects.get_or_create(global_subject=subject)
    w = Wallet.objects.get(global_subject=subject)
    if action == "history":
        cursor = int(r.GET.get("cursor", 2**63 - 1))
        require(0 < cursor < 2**63)
        global_history = r.GET.get("scope", "own")
        require(global_history in ("own", "global"))
        rows_query = w.transaction_set.filter(id__lt=cursor)
        if global_history == "global":
            allow("history_global")
        else:
            rows_query = rows_query.filter(issuer=t.issuer)
        rows = list(
            rows_query.order_by("-id")[
                :51
            ]
        )
        return dict(
            items=[dict(operation_id=str(i.operation_id), amount=i.amount, balance_after=i.balance_after, currency="DC", issuer=i.issuer) if global_history == "global" else receipt(i) for i in rows[:50]],
            next_cursor=rows[49].id if len(rows) > 50 else None,
        )
    return dict(subject=subject, balance=w.available_balance, currency="DC")


def api(r, action, **kw):
    try:
        require(settings.LOCAL or r.is_secure(), 403, "https_required")
        data = route(r, action, **kw)
        response = JsonResponse(
            data,
            status=422
            if action == "write" and data.get("status") == "rejected"
            else 200,
        )
    except Error as e:
        response = JsonResponse({"error": e.args[1]}, status=e.args[0])
    except (Wallet.DoesNotExist, Transaction.DoesNotExist):
        response = JsonResponse({"error": "missing"}, status=404)
    except (ValueError, RecursionError):
        response = JsonResponse({"error": "invalid_request"}, status=400)
    except DatabaseError:
        response = JsonResponse({"error": "temporary"}, status=503)
    response["Cache-Control"] = "no-store"
    if response.status_code == 401:
        response["WWW-Authenticate"] = "Basic" if action == "token" else "Bearer"
    return response


urlpatterns = [
    path(url, api, {"action": action})
    for url, action in [
        ("oauth/token", "token"),
        ("v1/wallets/<subject>", "create"),
        ("v1/wallets/<subject>/balance", "balance"),
        ("v1/wallets/<subject>/transactions", "history"),
        ("v1/operations", "write"),
        ("v1/operations/history", "issuer_history"),
        ("v1/operations/by-key/<key>", "lookup"),
        ("v1/operations/<uuid:oid>", "lookup"),
    ]
]
