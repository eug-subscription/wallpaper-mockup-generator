# The manual process today, and what it requires of the app

Source: the team guide "Quick Guide to Creating Mockups with AI (5–10 Minutes per Product)" in ClickUp (How to create listings), read on 6 Nov 2026.
https://doc.clickup.com/9013001639/d/h/8ckezd7-133/2cfc6a45e4aba1e/8ckezd7-1953

## 1. Steps
1. Open ChatGPT, signed in with the Funky Design Google account.
2. Start a new chat. Upload the wallpaper design (a wall mural or a seamless pattern). Paste the prompt below.
3. Open the Drive folder "Mockups for Banana" (`1FJRUwDHGhvdWez5-w_alauHxK2So2RIQ`). Select mockups that match the design in style and colour palette. Upload them to ChatGPT.
   - The guide's warning: ChatGPT sometimes processes 8 mockups at once successfully, but it may also make mistakes. When starting out, process one at a time and review each result.
4. Send the prompt.
5. Review the finished mockups, download them, and upload them to the corresponding product folder.

## 2. The prompt (verbatim)
> I need to replace wallpaper designs in mockups. I will provide a wallpaper design and mockups. You must apply the provided wallpaper design to each mockup exactly as it is, without redesigning or reinterpreting it.
>
> The main rule is to preserve the original wallpaper design as accurately as possible. Do not redraw it, change its elements, colors, composition, or proportions, or invent a different but similar-looking design.
>
> It is very important to maintain the correct scale and proportions. If it is a pattern, it must look like real wallpaper with a realistic repeat size. If it is a mural, it must appear as one large composition covering the entire wall. In close-up views, do not shrink the whole mural into a small image. Instead, show a naturally cropped section of the large mural, as if it truly covers the entire wall.
>
> Preserve the original interior mockup as accurately as possible, including its composition, furniture placement, room architecture, windows, doors, perspective, lighting, shadows, and camera angle. Do not regenerate the entire interior.
>
> Furniture, bedding, sofas, pillows, rugs, and other decor colors may be adjusted to complement the new wallpaper design. However, do not change the shape, placement, or overall composition of objects unless I explicitly request it.
>
> Remove paintings, posters, wall art, visible text, and logos by default unless I specifically ask you to keep or replace them.
>
> If I say "replace the wallpaper on the accent wall only," apply the design only to that wall or the specified surface. Do not automatically cover other walls, ceilings, furniture, or other surfaces.
>
> If the wallpaper is inside an architectural frame, arch, niche, panel, cabinet, headboard, or another defined area, apply the design only within that area, preserving all frames, moldings, panels, and architectural details.
>
> The final result must look like a realistic professional interior photograph, with physically believable perspective, lighting, shadows, and natural interaction between the wallpaper and the wall surface.
>
> Always follow this priority order:
> 1. Preserve the provided wallpaper design exactly.
> 2. Maintain the correct scale and proportions.
> 3. Preserve the original mockup's architecture and composition.
> 4. Apply the wallpaper only to the specified surfaces.
> 5. Adjust surrounding colors to match the wallpaper if requested.
> 6. Remove paintings, text, and logos unless instructed otherwise.
>
> Most importantly, the first wallpaper design I send in a message is the only reference for all subsequent mockups in that message until I provide a new design. Do not invent another design or replace it with a similar one. Use my exact reference.

## 3. Each rule mapped to the app

| Rule in the prompt | How the app meets it | Where |
|---|---|---|
| Apply the design exactly; don't redraw, recolour or reinterpret | Code places the design; no generative model sees it. A fidelity check runs on every render. | RENDER_ENGINE §1, §5 |
| Pattern: realistic repeat size | Tiled at the true repeat in inches (default 28 in) using the mockup's measured scale. | RENDER_ENGINE §3.5, §4.3 |
| Mural: one large composition covering the wall | Mural height = wall height by default; width from the artwork. | RENDER_ENGINE §4.2 |
| Close-ups show a cropped section of the mural, not a shrunken copy | Same scale logic applies to detail mockups: the wall's real size decides how much of the mural is visible. Needs scale from reference objects when ceiling and floor are out of frame. | RENDER_ENGINE §3.5 |
| Preserve the room: composition, furniture, architecture, perspective, lighting, shadows, camera | The room photo is kept; only wall pixels change, lit by the room's own light map, with objects in front masked out. | RENDER_ENGINE §3.6, §4 |
| Don't regenerate the interior | Generative AI edits the room only for clean plates and upscaling, and the result is verified against the original. | RENDER_ENGINE §3.2 |
| Décor colours may be adjusted to complement the design | **Not in v1.** Listed under "Later": AI recolours décor, then the exact wallpaper is pasted back. | HANDOVER §15 |
| Remove paintings, posters, wall art, text and logos by default | Done once per mockup in the clean-plate step, for the target wall. | RENDER_ENGINE §3.2 |
| Accent wall only | One target wall per mockup, chosen at preparation; nothing else is touched. | RENDER_ENGINE §3.1, §3.3 |
| Inside an arch, niche, panel, cabinet or headboard only; keep frames and mouldings | The wall mask is the framed area only. Hard cases go to "Needs a fix" or "Excluded". | RENDER_ENGINE §3.3, HANDOVER §5.4 |
| Looks like a realistic professional photograph | Light map, soft-edge alpha and preserved grain. Judged by the owner on the test set in Phase 1. | HANDOVER §10 |
| One design is the only reference for all mockups in the batch | A product has exactly one design; all 10 renders use that file. | HANDOVER §4.4 |
| Select mockups that match in style and colour palette | AI selection with slots, style, theme and palette scoring; the user can swap. | HANDOVER §6 |
| Review, download, upload to the product folder | Review grid, then Save to Drive (Etsy and Shopify versions). | HANDOVER §7, §8 |

## 4. What the app adds beyond the manual process
- A fixed set structure (10 slots in listing order) with variety rules.
- Two export formats per image, sized for Etsy and Shopify.
- A quality-gated mockup library, with a gaps report.
- History of products and an audit trail.
