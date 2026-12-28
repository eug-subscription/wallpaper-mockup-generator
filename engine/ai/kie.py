"""kie.ai implementation of the AI provider interface (HANDOVER §4.8, §14 item 13).

What kie.ai's API does, as tested on 7 Dec 2026:
- Errors come back as HTTP 200 with the real code in the JSON body (`code`), so retries read the body.
- Chat models are synchronous and OpenAI-compatible, take base64 data URIs as images, and honour a JSON-schema
  `response_format`. `gemini-3-8-flash` often answers code 503 "channel_paused", so several models can be listed
  and are tried in order. They think at `reasoning_effort` "high" unless told otherwise, and the thinking is charged
  for: "low" cost half as much on the listing text (19 Dec 2026).
- Image models only take input images by URL: the photo is first uploaded to kie.ai's file host (kept 24 hours).
  They run as tasks: createTask, then poll recordInfo until `success` or `fail`. Results are deleted after 14 days,
  so they're downloaded straight away. Failed tasks aren't charged.
- Both report what a call cost: `credits_consumed` on a chat answer and `creditsConsumed` on a finished task
  (checked against the balance, 10 Dec 2026). `meter` receives each paid call, so the app can count only its own
  spend on a shared account (api/costs.py). `allow` is asked before each paid call, after the cache: what it raises
  stops the call, and goes past everything here that catches an AIError (api/limits.py).

Answers are cached in `cache_dir`. With `keep_edits` off, new edited photos aren't: for a caller that saves them itself.
"""

import json
import logging
import threading
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import httpx
import numpy as np

from engine.ai.base import UNAVAILABLE, AIError, AIUnavailable
from engine.imaging import content_hash, data_uri, decode, encode, resize_long_side

API = "https://api.kie.ai"
UPLOAD = "https://kieai.redpandaai.co/api/file-base64-upload"
RETRY_CODES = {429, 455, 500, 501, 502, 503, 504}
DESCRIBE_MAX_SIDE = 1024
USD_PER_CREDIT = 0.005  # kie.ai sells 1,000 credits for $5 (kie.ai/pricing, HANDOVER §12)

log = logging.getLogger(__name__)


class KieProvider:
    def __init__(
        self,
        api_key: str,
        vision_models: list[str],
        image_model: str,
        cache_dir: Path | None = None,
        client: httpx.Client | None = None,
        attempts: int = 3,
        poll_interval: float = 3.0,
        task_deadline: float = 600.0,
        sleep=time.sleep,
        meter: Callable[[dict], None] | None = None,
        allow: Callable[[], None] | None = None,
        keep_edits: bool = True,
    ):
        if not api_key:
            raise AIError("KIE_API_KEY is not set")
        self._key = api_key
        self.vision_models = vision_models
        self.image_model = image_model
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self._http = client or httpx.Client(timeout=httpx.Timeout(180.0, connect=15.0))
        self._attempts = attempts
        self._poll = poll_interval
        self._deadline = task_deadline
        self._sleep = sleep
        self._meter = meter
        self._allow = allow or (lambda: None)
        self._keep_edits = keep_edits
        self.stats: Counter = Counter()  # calls actually made (not cached), for cost reports
        self._lock = threading.Lock()

    def _count(self, what: str) -> None:
        with self._lock:
            self.stats[what] += 1

    def _charge(self, kind: str, model: str, credits, ref: str | None) -> None:
        """Pass one paid call to the meter, priced by the credits kie.ai says it took."""
        if credits is None:
            log.warning("kie %s %s reported no credits", kind, ref)
        if self._meter:
            c = float(credits or 0)
            self._meter(
                {"provider": "kie", "kind": kind, "model": model, "credits": c, "usd": c * USD_PER_CREDIT, "ref": ref}
            )

    def balance(self) -> float:
        """Credits left on the kie.ai account (the whole account, not only this app's use). One try, 10 s."""
        try:
            r = self._http.get(
                f"{API}/api/v1/chat/credit", headers={"Authorization": f"Bearer {self._key}"}, timeout=10.0
            )
            body = r.json()
            return float(body["data"])
        except (httpx.TransportError, json.JSONDecodeError, KeyError, TypeError, ValueError) as e:
            raise AIError(f"kie balance: {type(e).__name__}") from e

    # ---------- HTTP with retries ----------
    def _call(self, method: str, url: str, **kwargs) -> dict:
        """One JSON call. Retries network errors, HTTP 5xx and retryable body codes, then raises AIUnavailable; any
        other error raises AIError at once."""
        path = httpx.URL(url).path
        last = ""
        for attempt in range(1, self._attempts + 1):
            t0 = time.perf_counter()
            try:
                r = self._http.request(method, url, headers={"Authorization": f"Bearer {self._key}"}, **kwargs)
                body = r.json()
            except (httpx.TransportError, json.JSONDecodeError) as e:
                last = type(e).__name__
                log.warning("kie %s %s failed (%s), attempt %d", method, path, last, attempt)
            else:
                code = body.get("code") if isinstance(body, dict) else None
                log.info(
                    "kie %s %s -> HTTP %d code %s in %.1f s",
                    method,
                    path,
                    r.status_code,
                    code,
                    time.perf_counter() - t0,
                )
                retryable = r.status_code >= 500 or r.status_code == 429 or code in RETRY_CODES
                if r.status_code < 400 and code in (None, 200):
                    return body
                last = f"HTTP {r.status_code} code {code}: {body.get('msg') if isinstance(body, dict) else ''}"
                if not retryable:
                    raise AIError(f"kie {path}: {last}")
            if attempt < self._attempts:
                self._sleep(2 ** (attempt - 1))
        raise AIUnavailable(f"kie {path}: {last} (after {self._attempts} attempts)")

    def _cache_get(self, key: str, suffix: str) -> bytes | None:
        if self.cache_dir and (p := self.cache_dir / f"{key}{suffix}").is_file():
            return p.read_bytes()
        return None

    def _cache_put(self, key: str, suffix: str, data: bytes) -> None:
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            (self.cache_dir / f"{key}{suffix}").write_bytes(data)

    # ---------- describe, ask ----------
    def describe(self, image: np.ndarray, prompt: str, schema: dict, reasoning_effort: str | None = None) -> dict:
        jpg = encode(resize_long_side(image, DESCRIBE_MAX_SIDE), ".jpg", 90)
        asked = (",".join(self.vision_models), prompt, json.dumps(schema, sort_keys=True), jpg)
        key = content_hash("describe", *asked, *_effort(reasoning_effort))
        content = [{"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": data_uri(jpg)}}]
        return self._chat(key, content, schema, reasoning_effort)

    def ask(self, prompt: str, schema: dict, reasoning_effort: str | None = None) -> dict:
        asked = (",".join(self.vision_models), prompt, json.dumps(schema, sort_keys=True))
        key = content_hash("ask", *asked, *_effort(reasoning_effort))
        return self._chat(key, [{"type": "text", "text": prompt}], schema, reasoning_effort)

    def _chat(self, key: str, content: list[dict], schema: dict, reasoning_effort: str | None = None) -> dict:
        """One chat completion answering as JSON, cached under `key`; the vision models are tried in order. When
        every one fails with a temporary error, AIUnavailable says so in plain words, with what each answered as its
        cause."""
        if cached := self._cache_get(key, ".json"):
            return json.loads(cached)
        self._allow()
        body = {
            "messages": [{"role": "user", "content": content}],
            "stream": False,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": schema},
            },
        }
        if reasoning_effort is not None:
            body["reasoning_effort"] = reasoning_effort
        errors = []
        temporary = bool(self.vision_models)
        for model in self.vision_models:
            try:
                self._count("chat")
                out = self._call("POST", f"{API}/{model}-openai/v1/chat/completions", json=body)
            except AIError as e:
                errors.append(f"{model}: {e}")
                temporary = temporary and isinstance(e, AIUnavailable)
                continue
            self._charge("chat", model, out.get("credits_consumed"), out.get("id"))  # paid, even if unreadable
            try:
                text = out["choices"][0]["message"]["content"]
                result = json.loads(_strip_fences(text))
            except (KeyError, IndexError, TypeError, json.JSONDecodeError) as e:
                errors.append(f"{model}: {e}")
                temporary = False
                continue
            self._cache_put(key, ".json", json.dumps(result).encode())
            return result
        failed = AIError("chat failed on every model: " + "; ".join(errors))
        if temporary:
            log.warning("%s", failed)
            raise AIUnavailable(UNAVAILABLE) from failed
        raise failed

    # ---------- edit_image ----------
    def edit_image(self, image: np.ndarray, instruction: str, size: str = "4K", variant: int = 0) -> np.ndarray:
        jpg = encode(image, ".jpg", 95)
        key = content_hash("edit", self.image_model, size, instruction, str(variant), jpg)
        if cached := self._cache_get(key, ".png"):
            return decode(cached)
        self._allow()
        url = self._upload(jpg)
        errors = []
        for _ in range(2):  # a failed task, or a missing or expired result, is retried once
            try:
                result = self._run_task(
                    {
                        "prompt": instruction,
                        "image_input": [url],
                        "aspect_ratio": "auto",
                        "resolution": size,
                        "output_format": "png",
                    }
                )
                out = self._download(result)
            except AIError as e:
                errors.append(str(e))
                continue
            if self._keep_edits:
                self._cache_put(key, ".png", encode(out, ".png"))
            return out
        raise AIError("edit_image failed: " + "; ".join(errors))

    def _upload(self, jpg: bytes) -> str:
        body = {"base64Data": data_uri(jpg), "uploadPath": "mockups", "fileName": f"{content_hash(jpg)[:16]}.jpg"}
        out = self._call("POST", UPLOAD, json=body)
        try:
            return out["data"]["downloadUrl"]
        except (KeyError, TypeError) as e:
            raise AIError(f"upload response without downloadUrl: {e}") from e

    def _run_task(self, inp: dict) -> dict:
        self._count(f"task_{inp.get('resolution', '')}")
        out = self._call("POST", f"{API}/api/v1/jobs/createTask", json={"model": self.image_model, "input": inp})
        task_id = out["data"]["taskId"]
        t0 = time.monotonic()
        while time.monotonic() - t0 < self._deadline:
            self._sleep(self._poll)
            data = self._call("GET", f"{API}/api/v1/jobs/recordInfo", params={"taskId": task_id})["data"]
            if data["state"] == "success":
                log.info("kie task %s succeeded, %s credits", task_id, data.get("creditsConsumed"))
                self._charge("image", self.image_model, data.get("creditsConsumed"), task_id)
                return data
            if data["state"] == "fail":
                raise AIError(f"task {task_id} failed: {data.get('failCode')} {data.get('failMsg')}")
        raise AIError(f"task {task_id} not finished after {self._deadline:.0f} s")

    def _download(self, task: dict) -> np.ndarray:
        try:
            url = json.loads(task["resultJson"])["resultUrls"][0]
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as e:
            raise AIError(f"task result without a URL: {e}") from e
        try:
            r = self._http.get(url)
        except httpx.TransportError as e:
            raise AIError(f"result download failed: {type(e).__name__}") from e
        if r.status_code != 200:
            raise AIError(f"result download HTTP {r.status_code} (missing or expired)")
        try:
            return decode(r.content)
        except ValueError as e:
            raise AIError("result is not an image") from e


def _effort(reasoning_effort: str | None) -> tuple[str, ...]:
    """Its part of the cache key: none when it isn't set, so the answers cached before it existed still count."""
    return () if reasoning_effort is None else (f"reasoning_effort={reasoning_effort}",)


def _strip_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = t.rsplit("```", 1)[0]
    return t
