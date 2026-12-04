import io
from pathlib import Path

import pytest

from ratsradar.pdftext import lade, text

DATEN = Path(__file__).parent / "daten"


class Antwort(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_pdf_mit_text():
    t, kz = text(DATEN / "mit_text.pdf")
    assert "Radweg" in t and kz is None


def test_scan_ohne_textebene():
    assert text(DATEN / "ohne_text.pdf") == (None, "pdf_ohne_text")


def test_defekte_datei_stuerzt_nicht_ab(tmp_path):
    (tmp_path / "x.pdf").write_bytes(b"kein pdf")
    assert text(tmp_path / "x.pdf") == (None, "pdf_defekt")


def test_fremder_host_wird_abgelehnt(tmp_path):
    with pytest.raises(ValueError):
        lade("https://ratsinfo.dresden.de/x.pdf", tmp_path / "x.pdf")


def test_laden_schreibt_und_ueberspringt_vorhandene(tmp_path):
    aufrufe = []

    def oeffne(req, timeout=None):
        aufrufe.append(req.full_url)
        return Antwort(b"%PDF-1.4 inhalt")
    ziel = tmp_path / "a" / "x.pdf"
    lade("http://oparl.dresden.de/files/1", ziel, oeffne=oeffne)
    lade("http://oparl.dresden.de/files/1", ziel, oeffne=oeffne)
    assert ziel.read_bytes() == b"%PDF-1.4 inhalt"
    assert aufrufe == ["https://oparl.dresden.de/files/1"]
