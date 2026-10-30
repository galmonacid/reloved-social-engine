"""Deterministic, textless image prompts for the ReLoved carousel format."""

from __future__ import annotations

from collections.abc import Sequence

from reloved_engine.hook_templates import Pillar
from reloved_engine.market_config import TARGET_CITY

Scene = str

BRAND_MOOD_LOCK = (
    "ReLoved visual identity throughout: bright, calm and welcoming, with soft natural daylight, "
    "open shadows, warm off-white and cream backgrounds, sage and muted olive accents, light "
    "natural wood and occasional greenery. Keep skin and object colours true to life. "
    "Express care, neighbourly generosity and the pleasure of giving useful things a second life. "
    "Use a clear focal object with breathing room and a few everyday details. "
    "Avoid dim rooms, muddy browns, sepia or amber casts, blue-grey light, heavy grain, harsh "
    "contrast, visual clutter, piles of laundry or paperwork, and guilt-driven waste imagery. "
)

STREET_LOCK = (
    f"Casual iPhone photo in a typical {TARGET_CITY} residential neighbourhood, portrait 9:16. "
    "Bright, soft British daylight, subtle phone-camera texture, eye-level framing, "
    "a mix of red-brick housing and modern estates, tidy front gardens, broad pavements, "
    "green verges and a glimpse of a redway-style shared path. "
    "Authentic lived-in feel. Not staged. Not cinematic. No AI-art style. No exaggerated colours. "
    "No American elements. No readable text, logos, labels, signs, notes, receipts or prices; "
    "any incidental writing is blurred and unreadable. "
)
HOME_LOCK = (
    f"Casual iPhone photo inside a typical modest {TARGET_CITY} family home, portrait 9:16. "
    "Soft daylight through a white UPVC window, subtle phone-camera texture, practical mixed "
    "furniture, light wood and warm off-white decor with soft green accents. The home feels "
    "lived-in and cared for, with a few everyday belongings and clear surfaces around the item. "
    "Modest and attainable, never luxurious or styled like a show home. "
    "Not staged. Not cinematic. No AI-art style. No exaggerated colours. No American elements. "
    "No readable text, logos, labels, signs, notes, receipts or prices; any incidental writing is "
    "blurred and unreadable. "
)
SHOP_LOCK = (
    f"Casual iPhone photo inside a small {TARGET_CITY} charity shop or modest shop aisle, "
    "portrait 9:16. "
    "Soft natural indoor lighting, subtle phone-camera texture, well-kept everyday shelves and a "
    "welcoming, browsable atmosphere. Not staged. Not cinematic. No AI-art style. No exaggerated colours. "
    "No American elements. No readable text, logos, labels, signs, notes, receipts or prices; "
    "any incidental writing is blurred and unreadable. "
)
# Keep the FLAT scene key for compatibility with existing drafts and the v1.2 schema.
LOCKS = {"STREET": STREET_LOCK, "FLAT": HOME_LOCK, "SHOP": SHOP_LOCK}

CLOSING_LIGHT_LOCK = (
    "Closing-slide mood: bright, warm and quietly optimistic, expressing the pleasure of an item "
    "being loved again. Use clean late-afternoon daylight, gentle warmth in cream, sage and soft "
    "green tones, natural skin and object colours, soft open shadows and an airy background. If the "
    "weather is visible, it is clear and dry. Avoid cloudy skies, flat grey light, blue-grey colour "
    "casts, gloom, harsh contrast, oversaturation or a polished advertising look. "
)

DEFAULT_SCENES: dict[Pillar, list[Scene]] = {
    "A_MACRO": ["STREET", "STREET", "FLAT", "STREET", "STREET", "STREET"],
    "B_DONOR": ["FLAT", "FLAT", "FLAT", "FLAT", "STREET", "STREET"],
    "C_FINDER": ["FLAT", "SHOP", "STREET", "STREET", "FLAT", "FLAT"],
}

BEATS: dict[Pillar, list[str]] = {
    "A_MACRO": [
        "A cared-for, usable {object_name} ready to pass on beside a tidy front garden.",
        "A close casual view of a usable {object_name} ready for a new owner.",
        "A used {object_name} at home, clearly functional and naturally placed.",
        "A {object_name} placed neatly by a front gate as if ready to pass on, with no note or sign.",
        "The {object_name} in another ordinary home setting, suggesting it has a next use.",
        "A {object_name} being used naturally in a modest home, with no posed people.",
    ],
    "B_DONOR": [
        "A used but functional {object_name} in a normal home setting.",
        "A closer view of the {object_name}, with normal wear but clearly not broken.",
        "The {object_name} sitting unused on a clear surface in the family home, casually framed.",
        "The {object_name} by a hallway or front door during an ordinary clear-out.",
        (
            f"The {{object_name}} placed neatly outside a {TARGET_CITY} home for someone to take, "
            "with no sign or note."
        ),
        "The {object_name} in use in a different modest home, casual and unposed.",
    ],
    "C_FINDER": [
        "A used {object_name} at home, as if considering whether to replace it, no visible branding.",
        (
            f"A similar {{object_name}} on a small {TARGET_CITY} charity-shop shelf; stickers and "
            "labels are unreadable."
        ),
        (
            f"A usable {{object_name}} placed neatly outside a {TARGET_CITY} home for someone to "
            "take, with no sign or note."
        ),
        "A close casual view of the usable {object_name} outside on the pavement.",
        "The {object_name} now at home, looking like part of ordinary daily life.",
        "The {object_name} being used naturally at home, warm but realistic everyday light.",
    ],
}


def build_image_prompts(
    pillar: Pillar, object_name: str, scene_plan: Sequence[Scene] | None = None
) -> list[str]:
    """Build six locked image prompts without allowing the copy model to invent them."""
    scenes = list(scene_plan) if scene_plan is not None else DEFAULT_SCENES[pillar]
    if len(scenes) != 6 or any(scene not in LOCKS for scene in scenes):
        raise ValueError("scene_plan must contain six values from FLAT, STREET, SHOP")
    prompts = [
        f"{LOCKS[scene]}{BRAND_MOOD_LOCK}Main focus: {beat.format(object_name=object_name)}"
        for scene, beat in zip(scenes, BEATS[pillar])
    ]
    final_beat = BEATS[pillar][-1].format(object_name=object_name)
    final_scene_lock = LOCKS[scenes[-1]].replace(
        "Bright, soft British daylight", "Bright, clear late-afternoon British daylight"
    )
    prompts[-1] = f"{final_scene_lock}{BRAND_MOOD_LOCK}{CLOSING_LIGHT_LOCK}Main focus: {final_beat}"
    return prompts
