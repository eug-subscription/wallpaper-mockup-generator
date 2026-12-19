# Code review: Shopify drafts, step 2 (`SHOPIFY_PLAN.md`) at `669cc49`, 19 Dec 2026

Review of Step 2 (`68ca143..669cc49`, including `0f77180`, `2c7533d`, `655d3a0`, and `669cc49`) against [SHOPIFY_PLAN.md](../SHOPIFY_PLAN.md), the approved [listing rules](shopify-listing-rules-2026-12-19.md) (section 2), [CLAUDE.md](../../CLAUDE.md), and the codebase.

**Verdict:** Step 2 is solid and ready for Step 3 after fixing a few small, concrete bugs in `api/shopify_text.py` (no blockers in `shopify_draft.py`, retries, caching, secrets, or Settings). No architecture or data-safety defects were found.

## Verification run at `669cc49`

- `pytest tests/test_shopify_text.py tests/test_shopify.py tests/test_about.py tests/test_env_example.py`: **87 passed**
- `uv run ruff check .`: **clean**
- `uv run ruff format --check .`: **clean** (118 files)
- `web`: `tsc --noEmit` and `eslint .`: **clean**
- Non-negotiables checked: design sent to chat model is resized to ≤ 1024 px (`api/products.py:1231`); no secrets/tokens in the diff; Drive save is never undone by AI or Shopify failures (`api/products.py:1228-1232`, `api/shopify_draft.py:313`); costs are metered under `purpose="product"` (`worker/jobs.py:209`).

---

## Verified issues

### R1 · Medium · `us_spelling()` corrupts valid words starting with `sombre` (`sombrero` → `somberro`)
**Where:** [api/shopify_text.py:88](../../api/shopify_text.py#L88), [api/shopify_text.py:120](../../api/shopify_text.py#L120), [api/shopify_text.py:130](../../api/shopify_text.py#L130)

`_BRITISH` compiles every entry in `_US` as an unbounded word prefix (`\b(?:...)(?!hound)`). Because `"sombre": "somber"` has no trailing boundary, it corrupts valid words that start with `sombre-` (and `"storey": "story"` turns `"storeyed"` into `"storyed"`):

```python
us_spelling("sombrero")  # -> 'somberro'
us_spelling("sombreros")  # -> 'somberros'
us_spelling("Sombrero")  # -> 'Somberro'
us_spelling("storeyed")  # -> 'storyed'
```

**Fix:** Restrict `"sombre"` so it does not match before `r` (or list exact forms `sombre\b`, `sombrely\b`, `sombreness\b`), and match `storey`/`storeys` with a trailing word boundary.

---

### R2 · Medium · `_BANNED` rejects the standalone adjective `"funky"`, contradicting the listing rules
**Where:** [api/shopify_text.py:155](../../api/shopify_text.py#L155), [shopify-listing-rules-2026-12-19.md:29](shopify-listing-rules-2026-12-19.md#L29), [L117](shopify-listing-rules-2026-12-19.md#L117)

Line 155 uses `r"\bfunky(?: designs?)?\b|\betsy\b"`, making `designs?` optional. Any ordinary use of the style adjective `"funky"` fails the check as if it were the shop's name:

```python
_banned("Funky Retro Geometric Mural Wallpaper in Orange and Teal", "EV181")
# -> ['"Funky" (the shop\'s name is never in the text)']
_banned("A funky 70s look for living rooms", "EV181")
# -> ['"funky" (the shop\'s name is never in the text)']
```

The approved rules ban `Funky Designs` (line 29) and specify *"only where there's one meaning: 'best quality', not 'best'"* (line 117). On retro/70s/eclectic designs this triggers an unnecessary second paid AI call.

**Fix:** Require `designs?`: `r"\bfunky designs?\b|\betsy\b"`.

---

### R3 · Medium · Metallic printed-artwork check is bypassed when another sentence says `"part of the printed artwork"` for non-metallic textures
**Where:** [api/shopify_text.py:625-626](../../api/shopify_text.py#L625-L626), [api/shopify_text.py:651-653](../../api/shopify_text.py#L651-L653)

Both `problems()` (line 625) and `clean_text()` (line 651) check only:

```python
if t["metallic"] and PRINTED not in " ".join(body).lower():
```

In the Step 2 samples ([shopify-step-2-samples.md:45](shopify-step-2-samples.md#L45), Magnolia, non-metallic), both Hydrogen (`"and the painted watercolor texture effect is part of the printed artwork."`) and Neon (`"Every blended watercolor wash and brushstroke ... is part of the printed artwork"`) spontaneously used `"part of the printed artwork"` for non-metallic watercolor/brushstroke textures.

Reproduced: when `metallic = ["gold"]` and paragraph 2 states `"the painted watercolor texture effect is part of the printed artwork"` without mentioning gold as printed, `problems()` does not flag the missing gold disclaimer and `clean_text()` does not append `"The gold effect is part of the printed artwork."`.

**Fix:** Check that each metal in `t["metallic"]` appears in a sentence containing `"part of the printed artwork"` (not just that `"part of the printed artwork"` appears anywhere in the description).

---

### R4 · Low · Measurement regex false-positives on quoted numbers/years
**Where:** [api/shopify_text.py:157](../../api/shopify_text.py#L157)

`\d\s?(?:[\"”″]|['’′](?!s))` flags any digit immediately followed by a closing double quote:

```python
_banned('Inspired by "1970" Bauhaus prints', "EV181")  # -> ['"0"" (no measurements)']
_banned('A retro "1960" poster look', "EV181")  # -> ['"0"" (no measurements)']
```

**Fix:** Avoid matching a closing double quote when paired with an opening quote before the number (or exclude quoted years).

---

### R5 · Low · Trailing Unicode ellipsis `"…"` (`U+2026`) is not stripped from alt texts
**Where:** [api/shopify_text.py:222](../../api/shopify_text.py#L222), [api/shopify_text.py:531](../../api/shopify_text.py#L531), [SHOPIFY_PLAN.md:146](../SHOPIFY_PLAN.md#L146)

`SHOPIFY_PLAN.md:146` requires alt texts with *"no full stop or '…' at the end"*. `cut()` does not append `"…"`, but neither `tidy_alts()` (`.rstrip(" .!?,;:")`) nor `cut()` (`[\s,;:|&–—-]+`) strips a `"…"` (`U+2026`) returned by the model:

```python
tidy_alts({"alts": {"01": "Blue wave mural in a living room…"}}, ["01"])
# -> {'01': 'Blue wave mural in a living room…'}
_alt_problems({"01": "Blue wave mural in a living room…"}, "EV200")
# -> []
```

**Fix:** Add `…` to `tidy_alts`'s `.rstrip(" .!?,;:…")` and `cut()`'s trailing punctuation strip.

---

### R6 · Low · `save_product(..., shopify_for=...)` raises an uncaught `TypeError` if `copy_ai` is left at its `None` default
**Where:** [api/products.py:1071](../../api/products.py#L1071), [api/products.py:1230-1232](../../api/products.py#L1230-L1232), [api/shopify_draft.py:313](../../api/shopify_draft.py#L313)

`save_product` declares `copy_ai: Callable | None = None`, then passes it straight to `CopyWriter(copy_ai, ...)` whenever `shopify_for` is truthy. When `CopyWriter.text()` or `CopyWriter.alts()` calls `self._provider()`, it raises `TypeError: 'NoneType' object is not callable`, which `shopify_draft.run()` does not catch (`except (ShopifyError, AIError, OSError)`).

`worker/jobs.py:209` always passes `copy_ai`, so live Save is unaffected, but any script or caller invoking `save_product(..., shopify_for=...)` with the default `copy_ai=None` will crash after Drive upload.

**Fix:** Default `copy_ai or shopify_text.copy_provider` in `save_product` (or raise `ValueError` up front if `shopify_for` is set without `copy_ai`).

---

### R7 · Very low · Fallback title in `clean_text()` bypasses `us_spelling()`
**Where:** [api/shopify_text.py:655](../../api/shopify_text.py#L655)

```python
"title": cut(t["title"] or _space(facts["name"]), TITLE[2]),
```

If the model returns an empty title on both tries and the staff working name has British spelling, `us_spelling()` is skipped:

```python
clean_text({}, lists, facts | {"name": "Grey watercolour floral mural"})["title"]
# -> 'Grey watercolour floral mural'
```

**Fix:** Wrap `_space(facts["name"])` in `us_spelling(...)`.
