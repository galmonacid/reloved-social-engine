# ReLoved visual locks v2

The application builds image prompts itself. The language model never writes an
image prompt and images must not contain readable words, labels, notes, prices,
signage, receipts or logos. Slide copy is always rendered afterwards by the
local overlay module.

The three permitted scenes are `FLAT`, `STREET` and `SHOP`. Each is locked to
casual iPhone realism in recognisably Milton Keynes settings: natural light,
ordinary wear, slight camera grain, no staged or cinematic treatment and no
American visual cues. Street scenes use plausible local cues such as mixed
red-brick and modern housing, green verges, broad pavements and redway-style
shared paths. They do not depend on landmarks or readable place signage.
Scene sequences are defined per pillar in
`reloved_engine.image_prompt_builder`.

Every scene shares the ReLoved brand mood: bright, calm and welcoming, soft
natural daylight, open shadows, warm off-white and cream, sage and muted olive
accents, light natural wood and occasional greenery. Keep object colours natural.
Show care, neighbourly generosity and the pleasure of reuse. Avoid dim interiors,
muddy browns, sepia or amber casts, heavy grain and guilt-driven waste imagery.

For backwards compatibility, `FLAT` remains the scene-plan key. Its home is
modest, lived-in and cared for, with a few everyday belongings and clear surfaces
around the item. Do not request piles of laundry, paperwork or crowded rooms.
Street scenes favour tidy front gardens and greenery rather than collection bins.

The closing slide adds bright, warm and quietly optimistic late-afternoon light.
Visible weather is clear and dry; all slides retain the shared brand palette.

## Download call to action

New drafts close with “Download ReLoved for iPhone. Link in bio.” and repeat the
download invitation in the caption. The local relevance remains in the story and
caption. Set the social profile link to the download destination before publishing.
Existing approved jobs and published assets are not rewritten automatically.

## Cost control

The engine generates three unique visuals for source slides 1, 3 and 6. It
reuses them locally across slide pairs 1–2, 3–4 and 5–6, preserving the
six-slide carousel while halving API image requests. The default model is
`gpt-image-1-mini` at explicit `medium` quality so a provider `auto` setting
cannot silently select a more expensive tier.

## Overlay specification

- Canvas: 1080 × 1920 pixels (9:16).
- Safe text area: x=90, y=300, width=900, maximum height=520. The 300px top
  inset keeps Reel copy below Instagram's account and audio overlays.
- Legibility: warm cream rounded card (#F8F7EF) at 96% opacity with deep green
  text (#1E412C), echoing the App Store palette.
- Typeface: bold Arial where present, otherwise DejaVu Sans Bold.
- Size: hook up to 104px; remaining slides up to 76px; never smaller than 58px.
- Alignment: left. A draft that cannot fit in three lines is rejected rather
  than rendered unreadably.

Raw images are stored under `jobs/<date>/assets/<post-id>/raw/`; overlaid
final images are stored under the sibling `final/` directory. Both are ignored
by Git.
