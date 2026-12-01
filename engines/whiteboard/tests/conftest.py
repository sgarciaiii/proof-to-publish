"""Shared test setup for the whiteboard engine.

Engine commands run as `python3 -I`, which drops the cwd from sys.path, so the
engine folder is put on the path here rather than relying on where pytest runs.
"""
import json
import sys
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parent.parent
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))


@pytest.fixture
def tmp_skin(tmp_path, monkeypatch):
    """Return a function that writes a throwaway skin and returns its slug.

    The skin starts as a copy of the shipped chalkboard skin with `overrides`
    applied. skin.SKINS_DIR is pointed at the temp folder for the test, so
    `skin.load(tmp_skin(font="Poppins"))` loads the throwaway.
    """
    import skin

    base = json.loads((skin.SKINS_DIR / "chalkboard.json").read_text())

    def make(**overrides):
        data = {**base, **overrides}
        (tmp_path / "tmpskin.json").write_text(json.dumps(data))
        monkeypatch.setattr(skin, "SKINS_DIR", tmp_path)
        return "tmpskin"

    return make
