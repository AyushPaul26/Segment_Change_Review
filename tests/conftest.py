import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "invoice-review"
SCRIPTS = ROOT / "skills" / "segment-change-review" / "scripts"
sys.path.insert(0, str(SCRIPTS))


@pytest.fixture
def intent():
    return json.loads((EXAMPLE / "intent.json").read_text(encoding="utf-8"))


@pytest.fixture
def capture():
    return json.loads((EXAMPLE / "capture.json").read_text(encoding="utf-8"))
