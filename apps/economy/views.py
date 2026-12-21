from django.core.paginator import Paginator
from django.shortcuts import render
from .models import Outbox
from .queue import binding, client


def history(request, shop=False):
    rows = Outbox.objects.filter(user=request.user).order_by("-created", "-pk")
    balance = None
    if shop:
        rows = rows.filter(reward__isnull=True)
    else:
        try:
            subject = binding(request.user)["subject"]
            response = client().balance(subject)
            if (
                response.get("subject") == subject
                and response.get("currency") == "DC"
                and type(response.get("balance")) is int
                and 0 <= response["balance"] < 2**63
            ):
                balance = response["balance"]
        except Exception:
            pass  # No local fallback or provider details in the UI.
    return render(
        request,
        "economy/history.html",
        dict(
            shop=shop,
            balance=balance,
            page=Paginator(rows, 25).get_page(request.GET.get("page")),
        ),
    )
