"""Aufgabe 9 Schritt 4: drei Zahlen aus export/kennzahlen.json mit direkter SQL-Abfrage gegenpruefen."""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ratsradar import config  # noqa: E402

k = json.loads((config.EXPORT / "kennzahlen.json").read_text(encoding="utf-8"))
c = sqlite3.connect(config.DB_PFAD)
zr = (config.ZEITRAUM_VON, config.ZEITRAUM_BIS)
umfang = c.execute("select count(*) from vorlage where im_umfang=1 and datum between ? and ?", zr).fetchone()[0]
mob = c.execute("""select count(*) from vorlage v join klasse k on k.vorlage_id=v.oparl_id
                   where v.im_umfang=1 and v.datum between ? and ? and k.mobilitaet=1 and k.fehler is null""", zr).fetchone()[0]
fehler = c.execute("""select count(*) from vorlage v join klasse k on k.vorlage_id=v.oparl_id
                      where v.im_umfang=1 and v.datum between ? and ? and k.fehler is not null""", zr).fetchone()[0]
tok = c.execute("""select sum(k.tokens_ein) from vorlage v join klasse k on k.vorlage_id=v.oparl_id
                   where v.im_umfang=1 and v.datum between ? and ?""", zr).fetchone()[0]
for name, export, sql in (("vorlagen_im_umfang", k["vorlagen_im_umfang"], umfang),
                          ("mobilitaet.anzahl", k["mobilitaet"]["anzahl"], mob),
                          ("klassifikation_fehler", k["klassifikation_fehler"], fehler),
                          ("modell.summe_tokens_ein", k["modell"]["summe_tokens_ein"], tok)):
    print(f"{name}: export {export} | sql {sql} | {'OK' if export == sql else 'ABWEICHUNG'}")
