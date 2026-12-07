"""kie.ai provider and fal.ai SAM 3 client against fake services: request shapes, retries, fallbacks, no secrets."""

import json
import logging

import httpx
import numpy as np
import pytest

from engine.ai import AIError, KieProvider
from engine.imaging import data_uri, encode
from engine.prep.segment import FalSam3

KEY = "kie-secret-key"
FAL = "fal-id:fal-secret"
IMG = np.full((40, 60, 3), 128, np.uint8)
SCHEMA = {"type": "object", "properties": {"room": {"type": "string"}}, "required": ["room"]}


def kie(handler, **kw):
    return KieProvider(
        KEY,
        ["gemini-a", "gemini-b"],
        "nano-banana-2-1",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        sleep=lambda s: None,
        poll_interval=0,
        **kw,
    )


def chat_reply(content):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}], "usage": {}})


def test_describe_sends_schema_and_image(caplog):
    seen = []

    def handler(req):
        seen.append(req)
        return chat_reply('{"room": "bedroom"}')

    caplog.set_level(logging.INFO)
    assert kie(handler).describe(IMG, "Which room?", SCHEMA) == {"room": "bedroom"}
    req = seen[0]
    assert str(req.url) == "https://api.kie.ai/gemini-a-openai/v1/chat/completions"
    assert req.headers["Authorization"] == f"Bearer {KEY}"
    body = json.loads(req.content)
    assert body["response_format"]["json_schema"]["schema"] == SCHEMA
    image = body["messages"][0]["content"][1]["image_url"]["url"]
    assert image.startswith("data:image/jpeg;base64,")
    assert KEY not in caplog.text


def test_describe_falls_back_when_first_model_is_paused():
    def handler(req):
        if "gemini-a" in str(req.url):
            return httpx.Response(200, json={"code": 503, "msg": "channel_paused"})
        return chat_reply('```json\n{"room": "kids"}\n```')

    assert kie(handler).describe(IMG, "q", SCHEMA) == {"room": "kids"}


def test_describe_raises_when_every_model_fails():
    with pytest.raises(AIError, match="every model"):
        kie(lambda req: httpx.Response(200, json={"code": 503, "msg": "paused"})).describe(IMG, "q", SCHEMA)


def test_describe_caches_by_content(tmp_path):
    calls = []

    def handler(req):
        calls.append(1)
        return chat_reply('{"room": "hall"}')

    p = kie(handler, cache_dir=tmp_path)
    assert p.describe(IMG, "q", SCHEMA) == p.describe(IMG, "q", SCHEMA) == {"room": "hall"}
    assert len(calls) == 1


def task_handler(results, states):
    """Fake upload, createTask, recordInfo and the result host."""
    log = []
    png = encode(np.full((80, 120, 3), 200, np.uint8), ".png")

    def handler(req):
        log.append((req.method, req.url.path))
        if req.url.host == "kieai.redpandaai.co":
            body = json.loads(req.content)
            assert body["base64Data"].startswith("data:image/jpeg;base64,")
            return httpx.Response(200, json={"code": 200, "data": {"downloadUrl": "https://tempfile.example/in.jpg"}})
        if req.url.path == "/api/v1/jobs/createTask":
            body = json.loads(req.content)
            assert body["model"] == "nano-banana-2-1"
            assert body["input"]["image_input"] == ["https://tempfile.example/in.jpg"]
            assert body["input"]["resolution"] == "4K"
            return httpx.Response(200, json={"code": 200, "data": {"taskId": "t1"}})
        if req.url.path == "/api/v1/jobs/recordInfo":
            state = states.pop(0)
            data = {"state": state}
            if state == "success":
                data["resultJson"] = json.dumps({"resultUrls": [results.pop(0)]})
            if state == "fail":
                data.update(failCode="500", failMsg="boom")
            return httpx.Response(200, json={"code": 200, "data": data})
        if req.url.host == "result.example":
            return httpx.Response(200, content=png) if req.url.path == "/ok.png" else httpx.Response(404)
        raise AssertionError(f"unexpected {req.url}")

    return handler, log


def test_edit_image_polls_until_success_and_downloads():
    handler, log = task_handler(["https://result.example/ok.png"], ["waiting", "generating", "success"])
    out = kie(handler).edit_image(IMG, "repaint the wall")
    assert out.shape == (80, 120, 3)
    assert log.count(("GET", "/api/v1/jobs/recordInfo")) == 3


@pytest.mark.parametrize(
    ("results", "states"),
    [
        (["https://result.example/ok.png"], ["fail", "success"]),  # failed task
        (["https://result.example/gone.png", "https://result.example/ok.png"], ["success", "success"]),  # expired URL
    ],
)
def test_edit_image_retries_once(results, states):
    handler, log = task_handler(results, states)
    out = kie(handler).edit_image(IMG, "x")
    assert out.shape == (80, 120, 3)
    assert log.count(("POST", "/api/v1/jobs/createTask")) == 2


def test_edit_image_gives_up_after_one_retry():
    handler, _ = task_handler([], ["fail", "fail"])
    with pytest.raises(AIError, match="edit_image failed"):
        kie(handler).edit_image(IMG, "x")


def test_non_retryable_error_is_not_retried():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(200, json={"code": 401, "msg": "You do not have access permissions"})

    with pytest.raises(AIError):
        kie(handler).describe(IMG, "q", {"type": "object"})
    assert len(calls) == 2  # once per model, no retries


def fal(handler):
    return FalSam3(FAL, client=httpx.Client(transport=httpx.MockTransport(handler)), sleep=lambda s: None)


def mask_png(h, w, box):
    m = np.zeros((h, w), np.uint8)
    y0, x0, y1, x1 = box
    m[y0:y1, x0:x1] = 255
    return data_uri(encode(m, ".png"), ".png")


def test_sam3_request_and_masks(caplog):
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(
            200,
            json={
                "masks": [{"url": mask_png(40, 60, (0, 0, 10, 10))}, {"url": mask_png(40, 60, (5, 5, 40, 60))}],
                "scores": [0.4, 0.9],
            },
        )

    caplog.set_level(logging.INFO)
    masks = fal(handler).segment(IMG, "wall")
    req = seen[0]
    assert req.headers["Authorization"] == f"Key {FAL}"
    assert req.headers["X-Fal-Store-IO"] == "0"
    body = json.loads(req.content)
    assert body["prompt"] == "wall" and body["sync_mode"] is True and body["apply_mask"] is False
    assert [round(m.score, 1) for m in masks] == [0.9, 0.4]  # best first
    assert masks[0].mask.shape == (40, 60) and masks[0].mask.sum() == 35 * 55
    assert "fal-secret" not in caplog.text


def test_sam3_retries_server_errors_and_handles_no_masks():
    responses = [httpx.Response(503), httpx.Response(200, json={"masks": [], "scores": []})]
    assert fal(lambda req: responses.pop(0)).segment(IMG, "elephant") == []
