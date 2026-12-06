import re

from ratsradar import config

LAUFWERKSPFAD = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]")


def test_kein_lokaler_laufwerkspfad_in_veroeffentlichten_dateien():
    dateien = [*config.WURZEL.joinpath("ratsradar").glob("*.py"), *config.WURZEL.joinpath("tests").glob("*.py"),
               *(config.WURZEL / n for n in ("README.md", "codebuch.md", "pyproject.toml"))]
    funde = [d.name for d in dateien if LAUFWERKSPFAD.search(d.read_text(encoding="utf-8"))]
    assert not funde, funde
