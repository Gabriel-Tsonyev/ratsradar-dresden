"""Erzeugt tests/daten/mit_text.pdf und tests/daten/ohne_text.pdf (erfundener Inhalt)."""
from pathlib import Path

from pypdf import PdfWriter

ZIEL = Path(__file__).resolve().parent.parent / "tests" / "daten"
ZIEL.mkdir(parents=True, exist_ok=True)

zeilen = [
    "Beschlussvorlage (erfundenes Testdokument)",
    "Gegenstand: Sanierung des Radweg-Abschnitts an der Beispielstrasse",
    "Der Radweg wird auf einer Laenge von 800 Metern erneuert und verbreitert.",
    "Die Gesamtkosten betragen 1.234.000 EUR und werden aus dem Haushalt gedeckt.",
    "Die Bauzeit betraegt voraussichtlich sechs Monate ab dem Fruehjahr.",
]
ops = ["BT", "/F1 11 Tf", "14 TL", "50 780 Td"]
for z in zeilen:
    ops.append(f"({z}) Tj T*")
ops.append("ET")
inhalt = "\n".join(ops).encode("latin-1")

objekte = [
    b"<< /Type /Catalog /Pages 2 0 R >>",
    b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
    b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    b"<< /Length " + str(len(inhalt)).encode() + b" >>\nstream\n" + inhalt + b"\nendstream",
]
pdf = bytearray(b"%PDF-1.4\n")
versatz = []
for i, o in enumerate(objekte, 1):
    versatz.append(len(pdf))
    pdf += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
xref = len(pdf)
pdf += f"xref\n0 {len(objekte) + 1}\n0000000000 65535 f \n".encode()
for v in versatz:
    pdf += f"{v:010d} 00000 n \n".encode()
pdf += f"trailer\n<< /Size {len(objekte) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
(ZIEL / "mit_text.pdf").write_bytes(bytes(pdf))

w = PdfWriter()
w.add_blank_page(width=595, height=842)
with open(ZIEL / "ohne_text.pdf", "wb") as f:
    w.write(f)
print("geschrieben:", sorted(p.name for p in ZIEL.glob("*.pdf")))
