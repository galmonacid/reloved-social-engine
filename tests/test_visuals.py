import pytest
from PIL import Image

from reloved_engine.image_prompt_builder import build_image_prompts
from reloved_engine.overlay import (
    BOX,
    CANVAS,
    INSTAGRAM_CANVAS,
    PANEL_ALPHA,
    PANEL_COLOUR,
    REEL_TOP_SAFE_AREA,
    render_instagram_overlays,
    render_overlays,
)


def test_image_prompts_are_locked_textless_and_follow_scene_plan():
    prompts = build_image_prompts(
        "C_FINDER", "kettle", ["FLAT", "SHOP", "STREET", "STREET", "FLAT", "FLAT"]
    )

    assert len(prompts) == 6
    assert "Milton Keynes family home" in prompts[0]
    assert "lived-in and cared for" in prompts[0]
    assert "clear surfaces around the item" in prompts[0]
    assert "Milton Keynes charity shop" in prompts[1]
    assert all("No readable text" in prompt for prompt in prompts)
    assert "bright, warm and quietly optimistic" in prompts[-1]
    assert "Avoid cloudy skies" in prompts[-1]
    assert "overcast" not in prompts[-1]
    assert "Avoid cloudy skies" not in prompts[0]


def test_image_prompt_builder_rejects_invalid_scene_plan():
    with pytest.raises(ValueError, match="scene_plan"):
        build_image_prompts("B_DONOR", "kettle", ["FLAT"])


def test_donor_home_prompt_places_unused_item_among_family_belongings():
    prompt = build_image_prompts("B_DONOR", "kettle")[2]

    assert "unused on a clear surface in the family home" in prompt
    assert "UK flat" not in prompt


def test_street_closing_prompt_replaces_overcast_light():
    prompt = build_image_prompts("A_MACRO", "chair")[-1]

    assert "Bright, clear late-afternoon British daylight" in prompt
    assert "overcast" not in prompt


def test_street_prompt_uses_milton_keynes_visual_cues():
    prompt = build_image_prompts("A_MACRO", "chair")[0]

    assert "Milton Keynes residential neighbourhood" in prompt
    assert "green verges" in prompt
    assert "redway-style shared path" in prompt


def test_overlay_renders_six_9_by_16_pngs(tmp_path):
    source = tmp_path / "source.png"
    Image.new("RGB", (600, 600), "steelblue").save(source)

    output = render_overlays([source] * 6, ["A short slide."] * 6, tmp_path / "final")

    assert len(output) == 6
    assert all(path.exists() and Image.open(path).size == CANVAS for path in output)
    # The cream card is composited, with enough opacity for consistent contrast.
    panel_pixel = Image.open(output[0]).getpixel((BOX[2] - 60, BOX[1] + 60))
    expected = tuple(round(base * (1 - PANEL_ALPHA / 255) + card * PANEL_ALPHA / 255)
                     for base, card in zip((70, 130, 180), PANEL_COLOUR))
    assert panel_pixel == expected


def test_reel_overlay_stays_below_instagram_header_controls():
    assert REEL_TOP_SAFE_AREA == 300
    assert BOX[1] >= REEL_TOP_SAFE_AREA


def test_overlay_rejects_copy_that_cannot_fit(tmp_path):
    source = tmp_path / "source.png"
    Image.new("RGB", (600, 600), "steelblue").save(source)

    with pytest.raises(ValueError, match="will not fit"):
        render_overlays([source] * 6, ["verylongword" * 100] * 6, tmp_path / "final")


def test_instagram_overlay_renders_six_4_by_5_jpegs(tmp_path):
    source = tmp_path / "source.png"
    Image.new("RGB", (600, 600), "steelblue").save(source)

    output = render_instagram_overlays(
        [source] * 6, ["A short slide."] * 6, tmp_path / "instagram"
    )

    assert len(output) == 6
    assert all(path.suffix == ".jpg" for path in output)
    assert all(Image.open(path).size == INSTAGRAM_CANVAS for path in output)
    assert all(Image.open(path).format == "JPEG" for path in output)


@pytest.mark.parametrize("pillar", ["A_MACRO", "B_DONOR", "C_FINDER"])
def test_brand_mood_applies_to_every_image_not_only_the_closing_slide(pillar):
    prompts = build_image_prompts(pillar, "chair")
    assert all("ReLoved visual identity throughout" in prompt for prompt in prompts)
    assert all("sage and muted olive" in prompt for prompt in prompts)
    assert all("neighbourly generosity" in prompt for prompt in prompts)
    assert all("Natural overcast" not in prompt for prompt in prompts)
    assert "collection bins" not in prompts[0]
