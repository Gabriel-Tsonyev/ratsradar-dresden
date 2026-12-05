from ratsradar import config
from ratsradar.klassifikation import PROMPT_FASSUNG, SYSTEM


def test_jedes_unterthema_steht_im_codebuch():
    seite = (config.WURZEL / "codebuch.md").read_text(encoding="utf-8")
    assert all(u in seite for u in config.UNTERTHEMEN)


def test_systemtext_kommt_aus_dem_codebuch():
    assert "Schulwegsicherheit" in SYSTEM and all(u in SYSTEM for u in config.UNTERTHEMEN)


def test_systemtext_ist_eine_zeile_fuer_cmd():
    assert not any(z in SYSTEM for z in ('"', "%", "\n", "\r"))


def test_prompt_fassung_ist_kurzer_hash():
    assert len(PROMPT_FASSUNG) == 12 and int(PROMPT_FASSUNG, 16) >= 0
