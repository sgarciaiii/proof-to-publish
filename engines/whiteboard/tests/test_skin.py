import json
from pathlib import Path

import pytest

import skin

SLUGS = ["cream", "chalkboard", "example"]
KEYS = {
    "board", "ink", "problem", "solution", "highlight", "font", "hand",
    "music_db", "circuit_traces", "max_groups",
}
ROLES = ["board", "ink", "problem", "solution", "highlight"]
ENGINE = Path(__file__).resolve().parent.parent


def test_palettes_match_spec():
    assert skin.load("chalkboard")["board"] == "#0E0F12"
    assert skin.load("cream")["solution"] == "#6B2BD9"
    assert skin.load("cream")["highlight"] == "#00E5FF"


def test_every_role_matches_the_spec_table():
    # The skins' table in README.md
    spec = {
        "chalkboard": ["#0E0F12", "#F4F1EC", "#FF6B57", "#5ECB7A", "#FFC24B"],
        "cream": ["#F7F3ED", "#111111", "#FF4D6D", "#6B2BD9", "#00E5FF"],
        "example": ["#FAFAF7", "#16161A", "#E5484D", "#3E63DD", "#F5A524"],
    }
    for slug, hexes in spec.items():
        s = skin.load(slug)
        assert [s[r] for r in ROLES] == hexes, slug


def test_hand_follows_board():
    assert skin.load("chalkboard")["hand"] == "light"
    assert skin.load("cream")["hand"] == "dark"
    assert skin.load("example")["hand"] == "dark"


def test_music_default():
    assert all(skin.load(s)["music_db"] == -24 for s in SLUGS)


def test_font_is_inter_everywhere():
    assert all(skin.load(s)["font"] == "Inter" for s in SLUGS)


def test_chalkboard_group_limit():
    assert skin.load("chalkboard")["max_groups"] == 4
    assert skin.load("cream")["max_groups"] is None
    assert skin.load("example")["max_groups"] is None


def test_circuit_traces_only_on_chalkboard():
    assert skin.load("chalkboard")["circuit_traces"] is True
    assert skin.load("cream")["circuit_traces"] is False
    assert skin.load("example")["circuit_traces"] is False


def test_load_returns_exactly_the_contract_keys():
    for slug in SLUGS:
        assert set(skin.load(slug)) == KEYS, slug


def test_poppins_rejected(tmp_skin):
    with pytest.raises(SystemExit, match="Roboto"):
        skin.load(tmp_skin(font="Roboto"))


def test_unknown_slug_names_the_choices():
    with pytest.raises(SystemExit, match="cream"):
        skin.load("nope")


def test_bad_hand_value_says_cause_and_fix(tmp_skin):
    with pytest.raises(SystemExit, match=r"hand.*'dark' or 'light'"):
        skin.load(tmp_skin(hand="chalk"))


def test_bad_hex_names_the_role(tmp_skin):
    with pytest.raises(SystemExit, match=r"solution.*#RRGGBB"):
        skin.load(tmp_skin(solution="purple"))


def test_missing_key_is_named(tmp_skin, tmp_path):
    tmp_skin()
    path = tmp_path / "tmpskin.json"
    data = json.loads(path.read_text())
    del data["max_groups"]
    path.write_text(json.dumps(data))
    with pytest.raises(SystemExit, match="max_groups"):
        skin.load("tmpskin")


def test_unknown_key_is_named(tmp_skin):
    with pytest.raises(SystemExit, match="glow"):
        skin.load(tmp_skin(glow=True))


def test_inter_is_bundled_with_its_license():
    from PIL import ImageFont

    fonts = ENGINE / "fonts"
    ttfs = sorted(fonts.glob("Inter*.ttf"))
    assert ttfs, "no Inter TTF in fonts/: re-fetch it from the rsms/inter release"
    for ttf in ttfs:
        family, _style = ImageFont.truetype(str(ttf), 40).getname()
        assert family == "Inter", ttf.name
    assert (fonts / "OFL.txt").read_text().startswith("Copyright")
    assert "SIL OPEN FONT LICENSE" in (fonts / "OFL.txt").read_text().upper()


@pytest.mark.parametrize("font", ["Helvetica", "inter", "Inter Bold", "", 7, None])
def test_any_font_but_inter_is_refused(tmp_skin, font):
    with pytest.raises(SystemExit) as e:
        skin.load(tmp_skin(font=font))
    assert "Inter" in str(e.value) and "Fix:" in str(e.value)


def test_underscore_keys_are_notes():
    data = json.loads((skin.SKINS_DIR / "example.json").read_text())
    assert any(k.startswith("_") for k in data), "example.json documents its roles in _ keys"
    assert set(skin.load("example")) == KEYS, "notes never reach the engine"
