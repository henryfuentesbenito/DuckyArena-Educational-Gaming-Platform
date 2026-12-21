"""Backend only. No fallback to H1."""

import base64, http.client, json, time, re
from urllib.parse import urlsplit, urlencode


class BankError(Exception):
    pass


class Uncertain(BankError):
    pass


def segment(value):
    if not re.fullmatch("[A-Za-z0-9_-][A-Za-z0-9_.:-]{0,127}", value):
        raise ValueError("identifier")
    return value


class BankClient:
    def __init__(self, url, issuer, secret):
        self.url = urlsplit(url)
        if self.url.scheme != "https" and not (
            self.url.scheme == "http" and self.url.hostname == "127.0.0.1"
        ):
            raise ValueError("HTTPS")
        self.basic = "Basic " + base64.b64encode(f"{issuer}:{secret}".encode()).decode()
        self.expiry = 0

    def _http(self, method, path, auth, data, ctype="application/json"):
        cls = (
            http.client.HTTPSConnection
            if self.url.scheme == "https"
            else http.client.HTTPConnection
        )
        conn = cls(self.url.hostname, self.url.port, timeout=3)
        try:
            conn.connect()
            conn.sock.settimeout(5)
            conn.request(
                method, path, data, {"Authorization": auth, "Content-Type": ctype}
            )
            res = conn.getresponse()
            if res.status >= 500 or res.status in (408, 429):
                raise OSError("temporary")
            if not 200 <= res.status < 300:
                raise BankError(res.status, res.read(1024))
            return json.loads(res.read())
        finally:
            conn.close()

    def call(self, method, path, p=None):
        for attempt in range(2):
            if time.monotonic() >= self.expiry:
                token = self._http(
                    "POST", "/oauth/token", self.basic,
                    urlencode({"grant_type": "client_credentials"}),
                    "application/x-www-form-urlencoded",
                )
                if not isinstance(token, dict) or not isinstance(token.get("access_token"), str) or not token["access_token"]:
                    raise ValueError("invalid token response")
                self.token = token["access_token"]
                self.expiry = time.monotonic() + 270
            try:
                return self._http(method, "/v1/" + path, "Bearer " + self.token,
                                  json.dumps(p) if p else None)
            except BankError as e:
                if e.args[0] != 401:
                    raise
                self.expiry = 0
                if attempt:
                    raise

    def provision(self, s):
        return self.call("PUT", "wallets/" + segment(s))

    def balance(self, s):
        return self.call("GET", "wallets/" + segment(s) + "/balance")

    def history(self, s, cursor=None):
        return self.call(
            "GET",
            "wallets/"
            + segment(s)
            + "/transactions"
            + ("" if cursor is None else "?cursor=" + str(int(cursor))),
        )

    def issuer_history(self, cursor=None):
        return self.call("GET", "operations/history" +
                         ("" if cursor is None else "?cursor=" + str(int(cursor))))

    def lookup(self, key):
        return self.call("GET", "operations/by-key/" + segment(key))

    def operation(self, oid):
        return self.call("GET", "operations/" + segment(oid))

    @staticmethod
    def _receipt(result, p):
        import uuid
        if not isinstance(result, dict) or result.get("request") != p:
            raise ValueError("unverified receipt")
        if result.get("status") == "rejected" and result.get("error") in ("insufficient_balance", "balance_limit"):
            raise BankError(422, result)
        if (result.get("status") != "applied" or result.get("currency") != "DC"
                or type(result.get("amount")) is not int or result["amount"] != p["amount"]
                or type(result.get("balance_after")) is not int
                or not 0 <= result["balance_after"] < 2**63
                or not isinstance(result.get("operation_id"), str)):
            raise ValueError("invalid receipt")
        uuid.UUID(result["operation_id"])
        return result

    def submit(self, **p):
        key = segment(p["idempotency_key"])
        transient = (OSError, http.client.HTTPException, ValueError, KeyError, TypeError)
        uncertain = False
        for attempt in range(3):
            try:
                return self._receipt(self.call("POST", "operations", p), p)
            except transient:
                uncertain = True
            except BankError as e:
                if not uncertain:
                    raise
            time.sleep(0.15 * 2**attempt)
            try:
                old = self.lookup(key)
                return self._receipt(old, p)
            except transient:
                continue
            except BankError as e:
                if e.args[0] == 422 and len(e.args) > 1 and isinstance(e.args[1], dict) and e.args[1].get("request") == p:
                    raise
                if e.args[0] != 404:
                    raise Uncertain(key) from e
        raise Uncertain(key)
