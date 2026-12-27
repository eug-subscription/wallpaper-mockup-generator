"""Shopify's GraphQL Admin API (SHOPIFY_PLAN.md, "Shopify connection"): a thin client for the shop's custom app.

The app gets a token from its client ID and secret by itself (client credentials grant, 24 hours) and asks again
when it runs out: no sign-in screen. That works only for a store in the app's own Shopify organisation. The token
request sends `Accept: application/json`, or Shopify answers its errors as an HTML page.

Reads are retried on network errors, throttling and 5xx. A mutation is retried only when Shopify says it wasn't run
(throttled, HTTP 429, or a refused token asked again), so a create that may have gone through is never sent twice;
otherwise it raises `ShopifyUnknown`, and the caller works out what happened. Requests are logged with the operation
name, status and time only: never the token, the secret or the variables.

Pinned to one API version: Shopify supports each for a year, so it's bumped once a year (HANDOVER §13).
"""

import json
import logging
import re
import time
from collections.abc import Callable
from pathlib import Path

import httpx

API_VERSION = "2026-10"
ATTEMPTS = 5
TOKEN_MARGIN = 300  # seconds: a token this close to running out is asked for again
STORE = re.compile(r"^[a-z0-9][a-z0-9-]*\.myshopify\.com$")
OPERATION = re.compile(r"^\s*(query|mutation)\s+(\w+)")

log = logging.getLogger(__name__)


class ShopifyError(Exception):
    """A Shopify call failed; the message is safe to show (no tokens or secrets)."""


class ShopifyUnavailable(ShopifyError):
    """Shopify didn't answer, or answered with a temporary fault: nothing was done, try again later."""


class ShopifyUnknown(ShopifyUnavailable):
    """A mutation's answer was lost (network or 5xx): Shopify may or may not have done it."""


def store_domain(value: str) -> str:
    """`ae2fac`, `ae2fac.myshopify.com` or its admin address -> `ae2fac.myshopify.com`. Raises ShopifyError for
    anything else: the token works only on the store's myshopify.com address, not a custom domain."""
    v = value.strip().lower().removeprefix("https://").removeprefix("http://").split("/")[0]
    if v.startswith("admin.shopify.com"):
        parts = value.strip().split("/store/")
        v = parts[1].split("/")[0].lower() if len(parts) > 1 else ""
    if v and "." not in v:
        v += ".myshopify.com"
    if not STORE.match(v):
        raise ShopifyError("the store's address is its myshopify.com one, such as your-store.myshopify.com")
    return v


def http_client() -> httpx.Client:
    """The HTTP client a Shopify connection uses (tests put a fake shop behind it)."""
    return httpx.Client(timeout=httpx.Timeout(60.0, connect=10.0))


def local_credentials(path: Path = Path("secrets/shopify.env")) -> tuple[str, str]:
    """The app's client ID and secret on a Mac (SHOPIFY_PLAN.md, "Shopify connection"), for scripts: the server keeps
    them encrypted with the connection instead."""
    if not path.is_file():
        raise ShopifyError(f"{path} is missing: see SHOPIFY_PLAN.md, Shopify connection")
    env = dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line and line[0] != "#")
    return env.get("SHOPIFY_CLIENT_ID", "").strip(), env.get("SHOPIFY_CLIENT_SECRET", "").strip()


def _messages(errors: list[dict]) -> str:
    return "; ".join(str(e.get("message", e)) for e in errors)[:1000]


class Shopify:
    """One store, through its custom app's client credentials."""

    def __init__(
        self,
        store: str,
        client_id: str,
        client_secret: str,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        if not client_id or not client_secret:
            raise ShopifyError("the Shopify app's client ID and secret are both needed")
        self.store = store_domain(store)
        self._id, self._secret = client_id, client_secret
        self._http = client or http_client()
        self._sleep = sleep
        self._token: str | None = None
        self._expires = 0.0
        self.scopes: set[str] = set()

    @property
    def endpoint(self) -> str:
        return f"https://{self.store}/admin/api/{API_VERSION}/graphql.json"

    # --- token ---------------------------------------------------------------------------------------------------

    def token(self) -> str:
        """The access token, asked for again when it's within TOKEN_MARGIN of running out."""
        if self._token and time.time() < self._expires - TOKEN_MARGIN:
            return self._token
        url = f"https://{self.store}/admin/oauth/access_token"
        body = {"client_id": self._id, "client_secret": self._secret, "grant_type": "client_credentials"}
        for attempt in range(1, ATTEMPTS + 1):
            t0 = time.perf_counter()
            try:
                r = self._http.post(url, json=body, headers={"Accept": "application/json"})
            except httpx.TransportError as e:
                log.warning("shopify token %s failed (%s), attempt %d", self.store, type(e).__name__, attempt)
                if attempt == ATTEMPTS:
                    raise ShopifyUnavailable(f"Shopify didn't answer ({type(e).__name__})") from e
            else:
                log.info("shopify token %s -> %d in %.2f s", self.store, r.status_code, time.perf_counter() - t0)
                if r.status_code == 200:
                    got = r.json()
                    self._token = got["access_token"]
                    self._expires = time.time() + float(got.get("expires_in", 86399))
                    self.scopes = set(filter(None, got.get("scope", "").split(",")))
                    return self._token
                if r.status_code < 500 and r.status_code != 429:
                    raise ShopifyError(self._token_refused(r))
                if attempt == ATTEMPTS:
                    raise ShopifyUnavailable(f"Shopify answered {r.status_code} to the token request")
            self._sleep(2 ** (attempt - 1))
        raise AssertionError("unreachable")

    def _token_refused(self, r: httpx.Response) -> str:
        try:
            got = r.json()
        except ValueError:
            got = {}
        code = got.get("error", "") if isinstance(got, dict) else ""
        if r.status_code == 404:
            return f"there's no Shopify store at {self.store}"
        plain = {
            "invalid_request": "Shopify refused the client secret: copy it again from the app's Settings in Shopify's "
            "Dev Dashboard",
            "shop_not_permitted": f"the app isn't allowed on {self.store}: the store must be in the same Shopify "
            "organisation as the app",
            "app_not_installed": f"the app isn't installed on {self.store}: install it from the Dev Dashboard",
            "application_cannot_be_found": "Shopify can't find an app with this client ID",
        }
        return plain.get(code) or f"Shopify refused the token request ({r.status_code} {code})".strip()

    # --- GraphQL -------------------------------------------------------------------------------------------------

    def query(self, document: str, variables: dict | None = None) -> dict:
        """A read: retried on network errors, throttling and 5xx. Returns `data`."""
        return self._graphql(document, variables, mutation=False)

    def mutate(self, document: str, variables: dict | None = None, field: str | None = None) -> dict:
        """A write, retried only when Shopify says it wasn't run. Returns the payload of `field` (the mutation's
        first field when not given) and raises ShopifyError on its userErrors."""
        data = self._graphql(document, variables, mutation=True)
        name = field or next(iter(data))
        payload = data.get(name) or {}
        # userErrors, or mediaUserErrors (productReorderMedia)
        errors = [e for k, v in payload.items() if k.lower().endswith("usererrors") for e in v or []]
        if errors:
            raise ShopifyError(f"Shopify refused {name}: {_messages(errors)}")
        return payload

    def _graphql(self, document: str, variables: dict | None, mutation: bool) -> dict:
        match = OPERATION.match(document)
        op = match.group(2) if match else "graphql"
        refreshed = False
        for attempt in range(1, ATTEMPTS + 1):
            headers = {"X-Shopify-Access-Token": self.token(), "Content-Type": "application/json"}
            t0 = time.perf_counter()
            try:
                r = self._http.post(
                    self.endpoint, headers=headers, content=json.dumps({"query": document, "variables": variables})
                )
            except httpx.TransportError as e:
                log.warning("shopify %s %s failed (%s), attempt %d", self.store, op, type(e).__name__, attempt)
                if mutation:
                    raise ShopifyUnknown(f"Shopify didn't answer {op} ({type(e).__name__})") from e
                if attempt == ATTEMPTS:
                    raise ShopifyUnavailable(f"Shopify didn't answer ({type(e).__name__})") from e
                self._sleep(2 ** (attempt - 1))
                continue
            log.info("shopify %s %s -> %d in %.2f s", self.store, op, r.status_code, time.perf_counter() - t0)
            if r.status_code == 401 and not refreshed:  # the token ran out early: nothing was run, ask again
                self._token, refreshed = None, True
                continue
            if r.status_code == 429:
                if attempt == ATTEMPTS:
                    raise ShopifyUnavailable("Shopify is busy (throttled): try again in a minute")
                self._sleep(float(r.headers.get("Retry-After", 2 ** (attempt - 1))))
                continue
            if r.status_code >= 500:
                if mutation:
                    raise ShopifyUnknown(f"Shopify answered {r.status_code} to {op}")
                if attempt == ATTEMPTS:
                    raise ShopifyUnavailable(f"Shopify answered {r.status_code}")
                self._sleep(2 ** (attempt - 1))
                continue
            if r.status_code in (401, 403):
                raise ShopifyError(
                    f"Shopify refused the app's access ({r.status_code}): check it in Settings › Shopify"
                )
            if r.status_code >= 400:
                raise ShopifyError(f"Shopify answered {r.status_code} to {op}")
            body = r.json()
            errors = body.get("errors") or []
            if any((e.get("extensions") or {}).get("code") == "THROTTLED" for e in errors):
                if attempt == ATTEMPTS:
                    raise ShopifyUnavailable("Shopify is busy (throttled): try again in a minute")
                self._sleep(self._throttle_wait(body))
                continue
            if errors:
                raise ShopifyError(f"Shopify refused {op}: {_messages(errors)}")
            return body.get("data") or {}
        raise AssertionError("unreachable")

    @staticmethod
    def _throttle_wait(body: dict) -> float:
        """Seconds until the query's cost is back in Shopify's bucket (its leaky-bucket numbers), 1–10 s."""
        cost = (body.get("extensions") or {}).get("cost") or {}
        status = cost.get("throttleStatus") or {}
        need = float(cost.get("requestedQueryCost") or 0) - float(status.get("currentlyAvailable") or 0)
        rate = float(status.get("restoreRate") or 50)
        return min(10.0, max(1.0, need / rate))

    def pages(self, document: str, variables: dict, path: list[str]) -> list[dict]:
        """Every node of a connection, page by page: `document` takes `$after` and selects `nodes` and `pageInfo
        { hasNextPage endCursor }` at `path` (field names from `data`)."""
        out: list[dict] = []
        after = None
        while True:
            conn = self.query(document, variables | {"after": after})
            for key in path:
                conn = (conn or {}).get(key) or {}
            out += conn.get("nodes") or []
            info = conn.get("pageInfo") or {}
            if not info.get("hasNextPage"):
                return out
            after = info["endCursor"]

    # --- staged uploads ------------------------------------------------------------------------------------------

    def upload(self, target: dict, filename: str, data: bytes, mime: str) -> None:
        """Send a file to a staged upload target (from stagedUploadsCreate): every parameter Shopify returned, as
        form fields, then the file. Safe to send again: the same target is overwritten, nothing in the shop yet."""
        fields = {p["name"]: p["value"] for p in target["parameters"]}
        host = httpx.URL(target["url"]).host
        for attempt in range(1, ATTEMPTS + 1):
            t0 = time.perf_counter()
            try:
                r = self._http.post(target["url"], data=fields, files={"file": (filename, data, mime)}, timeout=180)
            except httpx.TransportError as e:
                log.warning("shopify upload to %s failed (%s), attempt %d", host, type(e).__name__, attempt)
                if attempt == ATTEMPTS:
                    raise ShopifyUnavailable(f"the image upload didn't go through ({type(e).__name__})") from e
            else:
                log.info(
                    "shopify upload %s to %s -> %d in %.2f s", filename, host, r.status_code, time.perf_counter() - t0
                )
                if r.status_code < 300:
                    return
                if r.status_code < 500 and r.status_code != 429:
                    raise ShopifyError(f"the image upload was refused ({r.status_code})")
                if attempt == ATTEMPTS:
                    raise ShopifyUnavailable(f"the image upload failed ({r.status_code})")
            self._sleep(2 ** (attempt - 1))
