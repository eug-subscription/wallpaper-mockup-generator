"""kie.ai provider and fal.ai SAM 3 client against fake services: request shapes, retries, fallbacks, no secrets."""

import json
import logging

import httpx
import numpy as np
import pytest

from engine.ai import AIError, AIUnavailable, KieProvider
from engine.imaging import content_hash, data_uri, encode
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


def chat_reply(content, credits=0.25):
    return httpx.Response(
        200, json={"id": "c1", "choices": [{"message": {"content": content}}], "usage": {}, "credits_consumed": credits}
    )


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


def test_describe_says_so_plainly_when_every_model_is_down():
    def handler(req):
        if "gemini-a" in str(req.url):
            return httpx.Response(200, json={"code": 500, "msg": "internal error, please try again later."})
        raise httpx.ConnectError("no route")

    with pytest.raises(AIUnavailable) as e:
        kie(handler).describe(IMG, "q", SCHEMA)
    assert str(e.value) == "The AI service is temporarily unavailable"
    cause = str(e.value.__cause__)  # what each model answered stays in the traceback, for the alert's detail
    assert "every model" in cause and "gemini-a: kie" in cause and "gemini-b: kie" in cause


@pytest.mark.parametrize(
    "second",
    [
        httpx.Response(200, json={"code": 401, "msg": "Unauthorized"}),  # our key: waiting won't help
        httpx.Response(200, json={"id": "c", "choices": [{"message": {"content": "not json"}}]}),  # it did answer
    ],
)
def test_describe_is_not_temporary_unless_every_model_is_down(second):
    def handler(req):
        return second if "gemini-b" in str(req.url) else httpx.Response(200, json={"code": 503, "msg": "paused"})

    with pytest.raises(AIError, match="every model") as e:
        kie(handler).describe(IMG, "q", SCHEMA)
    assert not isinstance(e.value, AIUnavailable)


def test_reasoning_effort_is_sent_and_keeps_old_answers_cached(tmp_path):
    bodies = []

    def handler(req):
        bodies.append(json.loads(req.content))
        return chat_reply('{"room": "hall"}')

    p = kie(handler, cache_dir=tmp_path)
    # an answer cached before there was an effort to set, under the key it had then: still found
    schema = json.dumps(SCHEMA, sort_keys=True)
    old = {
        "describe": content_hash("describe", "gemini-a,gemini-b", "q", schema, encode(IMG, ".jpg", 90)),
        "ask": content_hash("ask", "gemini-a,gemini-b", "q", schema),
    }
    for key in old.values():
        (tmp_path / f"{key}.json").write_text('{"room": "cached"}')
    assert p.describe(IMG, "q", SCHEMA) == p.ask("q", SCHEMA) == {"room": "cached"} and not bodies
    # with an effort it's another question, sent with it and cached on its own
    assert p.describe(IMG, "q", SCHEMA, reasoning_effort="low") == {"room": "hall"}
    assert p.ask("q", SCHEMA, reasoning_effort="low") == {"room": "hall"}
    p.ask("q", SCHEMA, reasoning_effort="low")
    assert [b["reasoning_effort"] for b in bodies] == ["low", "low"]
    p.ask("another", SCHEMA)
    assert "reasoning_effort" not in bodies[2]  # as before: kie.ai's own setting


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
                data["creditsConsumed"] = 9.0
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


def test_edited_photos_are_kept_only_when_asked(tmp_path):
    ok = "https://result.example/ok.png"
    handler, _ = task_handler([ok, ok], ["success", "success"])
    keeps, doesnt = (kie(handler, cache_dir=tmp_path, keep_edits=k) for k in (True, False))
    doesnt.edit_image(IMG, "x")
    assert not list(tmp_path.iterdir())
    kept = keeps.edit_image(IMG, "x")
    assert [p.suffix for p in tmp_path.iterdir()] == [".png"]
    silent = kie(lambda req: pytest.fail("paid for again"), cache_dir=tmp_path, keep_edits=False)
    assert np.array_equal(silent.edit_image(IMG, "x"), kept)  # one kept before is still used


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


def test_meter_gets_each_paid_chat_once(tmp_path):
    charges = []
    p = kie(lambda req: chat_reply('{"room": "hall"}', credits=0.25), cache_dir=tmp_path, meter=charges.append)
    p.describe(IMG, "q", SCHEMA)
    p.describe(IMG, "q", SCHEMA)  # from the cache: not paid again
    assert charges == [
        {"provider": "kie", "kind": "chat", "model": "gemini-a", "credits": 0.25, "usd": 0.00125, "ref": "c1"}
    ]


def test_meter_counts_an_unreadable_answer_but_not_a_refused_call():
    def handler(req):
        if "gemini-a" in str(req.url):
            return httpx.Response(200, json={"code": 503, "msg": "channel_paused"})  # refused: not charged
        return chat_reply("not json", credits=0.1)  # answered, so charged

    charges = []
    with pytest.raises(AIError):
        kie(handler, meter=charges.append).describe(IMG, "q", SCHEMA)
    assert [(c["model"], c["credits"]) for c in charges] == [("gemini-b", 0.1)]


def test_meter_counts_finished_tasks_only():
    handler, _ = task_handler(["https://result.example/ok.png"], ["fail", "success"])
    charges = []
    kie(handler, meter=charges.append).edit_image(IMG, "x")
    assert charges == [
        {"provider": "kie", "kind": "image", "model": "nano-banana-2-1", "credits": 9.0, "usd": 0.045, "ref": "t1"}
    ]


def test_balance_reads_the_account_credits():
    def handler(req):
        assert req.url.path == "/api/v1/chat/credit" and req.headers["Authorization"] == f"Bearer {KEY}"
        return httpx.Response(200, json={"code": 200, "msg": "success", "data": 8043.8})

    assert kie(handler).balance() == 8043.8
    with pytest.raises(AIError):
        kie(lambda req: httpx.Response(200, json={"code": 401, "msg": "no", "data": None})).balance()


def fal(handler, meter=None):
    return FalSam3(FAL, client=httpx.Client(transport=httpx.MockTransport(handler)), sleep=lambda s: None, meter=meter)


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


def test_sam3_meter_gets_the_listed_price_per_request():
    responses = [httpx.Response(503), httpx.Response(200, json={"masks": []}, headers={"x-fal-request-id": "r1"})]
    charges = []
    fal(lambda req: responses.pop(0), meter=charges.append).segment(IMG, "wall")
    assert charges == [
        {"provider": "fal", "kind": "segment", "model": "sam-3", "credits": None, "usd": 0.005, "ref": "r1"}
    ]
