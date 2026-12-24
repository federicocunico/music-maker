import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture(autouse=True)
def stand_in_card(monkeypatch, request):
    """What other programs do with this computer's graphics card must not decide a test."""
    if "real_card" not in request.keywords:
        from fakes import CARD
        from music_maker.studio import computer

        monkeypatch.setattr(computer, "card", lambda: CARD)
