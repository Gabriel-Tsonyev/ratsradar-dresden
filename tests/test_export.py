import csv
import json

import pytest

from ratsradar.db import schreibe_klasse, schreibe_sitzungen, schreibe_tops, schreibe_vorlagen, verbinde
from ratsradar.export import schreibe
from ratsradar.klassifikation import Ergebnis

O = "https://oparl.dresden.de"


def vorlage(i, datum="2025-01-01", typ="Vorlage"):
    return {"id": f"{O}/papers/{i}", "name": "GEHEIMER_TITEL_MARKER", "date": datum, "paperType": typ,
            "consultation": [{"agendaItem": f"{O}/agendaitems/{i}", "meeting": f"{O}/meetings/{i}",
                              "organization": [f"{O}/organizations/1"], "role": "x"}]}


def basis(n=4):
    con = verbinde(":memory:")
    schreibe_vorlagen(con, {"data": [vorlage(i) for i in range(n)] + [vorlage(99, "2020-01-01"), vorlage(98, typ="Petition")]})
    schreibe_tops(con, {"data": [{"id": f"{O}/agendaitems/{i}", "meeting": f"{O}/meetings/{i}",
                                  "result": "Zustimmung" if i % 2 == 0 else "Vertagung"} for i in range(n)]})
    schreibe_sitzungen(con, {"data": [{"id": f"{O}/meetings/{i}", "start": f"2025-01-{11 + i}T17:00:00+01:00",
                                       "organization": [f"{O}/organizations/1"]} for i in range(n)]})
    return con


@pytest.fixture
def con_voll():
    con = basis()
    for i in range(4):
        schreibe_klasse(con, f"{O}/papers/{i}", Ergebnis(i < 2, "oepnv" if i < 2 else "keines", i == 3, None, 2.0, 1000, 80, 0.01),
                        None, "F")
    return con


@pytest.fixture
def con_mit_fehlern():
    con = basis()
    for i in range(4):
        fehler = "exit 1" if i < 2 else None
        schreibe_klasse(con, f"{O}/papers/{i}", Ergebnis(None if fehler else False, None if fehler else "keines", False,
                                                         fehler, 2.0, 1000, 80, 0.01), None, "F")
    return con


def test_spalten_sind_genau_die_erlaubten(tmp_path, con_voll):
    schreibe(con_voll, tmp_path, "2026-12-13")
    kopf = (tmp_path / "vorlagen.csv").read_text(encoding="utf-8").splitlines()[0]
    assert kopf == "oparl_id,datum,vorlagentyp,mobilitaet,unterthema,ohne_volltext,durchlaufzeit_tage,anzahl_gremien,vertagungen,ergebnis"


def test_kein_titel_im_export(tmp_path, con_voll):
    schreibe(con_voll, tmp_path, "2026-12-13")
    assert "GEHEIMER_TITEL_MARKER" not in (tmp_path / "vorlagen.csv").read_text(encoding="utf-8")
    assert "GEHEIMER_TITEL_MARKER" not in (tmp_path / "kennzahlen.json").read_text(encoding="utf-8")


def test_fehler_zeilen_werden_gezaehlt_nicht_versteckt(tmp_path, con_mit_fehlern):
    schreibe(con_mit_fehlern, tmp_path, "2026-12-13")
    k = json.loads((tmp_path / "kennzahlen.json").read_text(encoding="utf-8"))
    assert k["klassifikation_fehler"] == 2 and k["stand_datum"] == "2026-12-13"
    zeilen = list(csv.DictReader(open(tmp_path / "vorlagen.csv", encoding="utf-8")))
    assert sorted(z["mobilitaet"] for z in zeilen) == ["", "", "0", "0"]


def test_nur_umfang_und_zeitraum(tmp_path, con_voll):
    schreibe(con_voll, tmp_path, "2026-12-13")
    k = json.loads((tmp_path / "kennzahlen.json").read_text(encoding="utf-8"))
    assert k["vorlagen_im_umfang"] == 4
    assert len((tmp_path / "vorlagen.csv").read_text(encoding="utf-8").splitlines()) == 5


@pytest.mark.parametrize("datum", [None, ""])
def test_vorlage_im_umfang_ohne_datum_stoppt_den_export(tmp_path, datum):
    # Gabriel, 07.12.2026 (Schutztest): Der Zeitraumfilter wuerde sie still verlieren, also lieber abbrechen.
    con = basis()
    schreibe_vorlagen(con, {"data": [vorlage(50, datum)]})
    with pytest.raises(ValueError, match="1 Vorlage") as fehler:
        schreibe(con, tmp_path, "2026-12-13")
    assert "GEHEIMER_TITEL_MARKER" not in str(fehler.value)
    assert not (tmp_path / "vorlagen.csv").exists() and not (tmp_path / "kennzahlen.json").exists()


def test_ausserhalb_des_umfangs_ohne_datum_stoert_nicht(tmp_path):
    con = basis()
    schreibe_vorlagen(con, {"data": [vorlage(51, None, typ="Petition")]})
    schreibe(con, tmp_path, "2026-12-13")
    assert (tmp_path / "kennzahlen.json").exists()


def test_durchlaufzeit_je_gruppe(tmp_path, con_voll):
    schreibe(con_voll, tmp_path, "2026-12-13")
    g = json.loads((tmp_path / "kennzahlen.json").read_text(encoding="utf-8"))["durchlaufzeit_je_gruppe"]
    assert set(g) == {"Vergabe (VOB/VOL)", "sonstige Vorlage", "Antrag"}
    # Vorlage 0 (Mobilitaet, 10 Tage) und 2 (keine Mobilitaet, 12 Tage) sind beide Typ "Vorlage"
    assert g["sonstige Vorlage"]["mobilitaet"]["median"] == 10 and g["sonstige Vorlage"]["nicht_mobilitaet"]["median"] == 12
    assert g["Antrag"]["mobilitaet"]["n"] == 0


def test_kennzeichen_werden_gezaehlt(tmp_path, con_voll):
    con_voll.execute("update klasse set kennzeichen = 'pdf_ohne_text' where vorlage_id like '%/3'")
    schreibe(con_voll, tmp_path, "2026-12-13")
    k = json.loads((tmp_path / "kennzahlen.json").read_text(encoding="utf-8"))
    assert k["volltext_kennzeichen"] == {"text": 3, "pdf_ohne_text": 1}


def test_datum_nach_sitzung_wird_gezaehlt_und_nicht_gemessen(tmp_path, con_voll):
    # Vorlage 0 (beschlossen am 11.01.) und Vorlage 1 (nur vertagt, also ohnehin offen) bekommen ein Datum nach der Sitzung
    con_voll.execute("update vorlage set datum = '2025-01-20' where oparl_id like '%/0' or oparl_id like '%/1'")
    schreibe(con_voll, tmp_path, "2026-12-13")
    k = json.loads((tmp_path / "kennzahlen.json").read_text(encoding="utf-8"))
    # Review 1g: gezaehlt werden alle, ausgeschlossen nur die, die sonst eine Durchlaufzeit haetten
    assert k["datum_nach_sitzung"] == 2 and k["ausgeschlossen_datum_nach_sitzung"] == 1
    assert k["durchlaufzeit_tage"]["gesamt"]["n"] == 1 and k["ergebnisse"]["beschlossen"] == 2
    zeilen = {z["oparl_id"][-1]: z for z in csv.DictReader(open(tmp_path / "vorlagen.csv", encoding="utf-8"))}
    assert zeilen["0"]["durchlaufzeit_tage"] == ""


def test_bootstrap_fest_und_deterministisch():
    from ratsradar.export import bootstrap_median_abstand
    mob, rest = [1, 2, 3, 4, 5], [10, 11, 12, 13, 14]
    a = bootstrap_median_abstand(mob, rest, ziehungen=500, startwert=20261204)
    assert a == bootstrap_median_abstand(mob, rest, ziehungen=500, startwert=20261204)
    assert a["abstand"] == 9 and a["ziehungen"] == 500 and a["startwert"] == 20261204
    # Jede Ziehung liegt zwischen 10 - 5 und 14 - 1
    assert 5 <= a["ci95"][0] <= 9 <= a["ci95"][1] <= 13


def test_bootstrap_ohne_unterschied_schliesst_null_ein():
    from ratsradar.export import bootstrap_median_abstand
    werte = [3, 8, 1, 9, 4, 7, 2, 6]
    a = bootstrap_median_abstand(werte, list(reversed(werte)), ziehungen=500, startwert=1)
    assert a["abstand"] == 0 and a["ci95"][0] < 0 < a["ci95"][1]


def test_bootstrap_typmix_gewichtet_mit_mobilitaetsvorlagen():
    # Gabriel, 07.12.2026: typmix-bereinigter Abstand zusaetzlich zum gepoolten
    from ratsradar.export import bootstrap_typmix
    # ungleiche Zellgroessen, damit die Gewichtsart den Wert aendert (Pruefer M1)
    zellen = {"a": ([10, 10, 10], [20]), "b": ([5], [5, 5, 5]), "c": ([], [1])}
    t = bootstrap_typmix(zellen, ziehungen=200, startwert=1)
    # (3 * 10 + 1 * 0) / 4; Gruppe c ohne Mobilitaetsvorlage faellt weg
    assert t["abstand"] == 7.5 and t["ci95"] == [7.5, 7.5] and t["gewichte"] == {"a": 3, "b": 1}
    assert t["ziehungen"] == 200 and t["startwert"] == 1
    # Gewicht uebrige: (1 * 10 + 3 * 0) / 4; Gewicht alle: (4 * 10 + 4 * 0) / 8
    assert bootstrap_typmix(zellen, ziehungen=200, startwert=1, gewicht="uebrige")["abstand"] == 2.5
    assert bootstrap_typmix(zellen, ziehungen=200, startwert=1, gewicht="alle")["abstand"] == 5.0
    with pytest.raises(ValueError):
        bootstrap_typmix(zellen, ziehungen=200, startwert=1, gewicht="mittel")


def test_bootstrap_typmix_mit_einer_gruppe_gleich_dem_einfachen_bootstrap():
    # Pruefer M2: pinnt die Ziehungsreihenfolge (erst uebrige, dann Mobilitaet)
    from ratsradar.export import bootstrap_median_abstand, bootstrap_typmix
    mob, rest = [3, 9, 14, 2, 30, 7, 7], [12, 40, 5, 33, 21, 18, 9, 60]
    t = bootstrap_typmix({"a": (mob, rest)}, ziehungen=1000, startwert=7)
    e = bootstrap_median_abstand(mob, rest, ziehungen=1000, startwert=7)
    assert t["ci95"] == [round(e["ci95"][0], 1), round(e["ci95"][1], 1)] and t["abstand"] == round(e["abstand"], 1)


SOLL_TYPMIX = (5.0, [1.0, 18.2])  # festgehalten 07.12.2026 mit Python 3.14, random.Random(5)


def test_bootstrap_typmix_gruppenreihenfolge_festgenagelt():
    # Pruefer M2: fester Sollwert fuer zwei Gruppen; aendert sich die Gruppenreihenfolge, faellt der Test
    from ratsradar.export import bootstrap_typmix
    zellen = {"a": ([1, 5, 9, 2], [10, 30, 12, 7]), "b": ([4, 8], [6, 20, 3])}
    t = bootstrap_typmix(zellen, ziehungen=300, startwert=5)
    assert (t["abstand"], t["ci95"]) == SOLL_TYPMIX
    assert bootstrap_typmix(dict(reversed(zellen.items())), ziehungen=300, startwert=5)["ci95"] != t["ci95"]


def test_zellen_trennen_gruppe_und_klasse():
    # Pruefer K4: mehrere Gruppen, Zeile ohne Durchlaufzeit faellt weg
    from ratsradar.export import _zellen
    z = lambda typ, mob, tage: {"vorlagentyp": typ, "mobilitaet": mob, "durchlaufzeit_tage": tage}
    klass = [z("Vorlage VOB", 1, 3), z("Vorlage VOL", 0, 4), z("Antrag CDU", 1, 50), z("Antrag", 0, 70),
             z("Vorlage", 1, 20), z("Vorlage OB", 0, 30), z("Vorlage", 0, None), z("EILT-Vorlage", 0, 9)]
    assert _zellen(klass) == {"Vergabe (VOB/VOL)": ([3], [4]), "sonstige Vorlage": ([20], [30, 9]),
                              "Antrag": ([50], [70])}


def test_bootstrap_typmix_deterministisch_und_leer():
    from ratsradar.export import bootstrap_typmix
    zellen = {"a": ([1, 5, 9, 2], [10, 30, 12, 7]), "b": ([4, 8], [6, 20, 3])}
    assert bootstrap_typmix(zellen, ziehungen=300, startwert=5) == bootstrap_typmix(zellen, ziehungen=300, startwert=5)
    assert bootstrap_typmix({"a": ([], [1]), "b": ([2], [])}, ziehungen=10, startwert=1) is None


def test_bootstrap_je_gruppe_und_typmix_im_export(tmp_path, con_voll):
    schreibe(con_voll, tmp_path, "2026-12-13")
    k = json.loads((tmp_path / "kennzahlen.json").read_text(encoding="utf-8"))
    j = k["bootstrap_je_gruppe"]
    assert list(j) == ["Vergabe (VOB/VOL)", "sonstige Vorlage", "Antrag"]
    assert j["Vergabe (VOB/VOL)"] is None and j["Antrag"] is None
    assert j["sonstige Vorlage"]["abstand"] == 2 and j["sonstige Vorlage"]["startwert"] == 20261204
    t = k["bootstrap_typmix_bereinigt"]
    assert t["abstand"] == 2 and t["gewichte"] == {"sonstige Vorlage": 1}
    a = k["bootstrap_typmix_andere_gewichte"]
    assert list(a) == ["uebrige", "alle"] and a["uebrige"]["gewichte"] == {"sonstige Vorlage": 1}
    assert a["alle"]["gewichte"] == {"sonstige Vorlage": 2}
    # die bisherige Hauptzahl bleibt
    assert k["bootstrap_median_abstand"]["abstand"] == 2


FAST_PERFEKT = {"tp": 10**6, "fp": 0, "fn": 0, "tn": 10**6}
def messung(kandidat=None, zufall=None, fassung="F", staemme=None):
    from ratsradar.muster import TITEL_MUSTER
    return {"label_quelle": "Referenzmodell X", "prompt_fassung": fassung,
            "titel_muster_staemme": list(TITEL_MUSTER) if staemme is None else staemme,
            "je_schicht": {"kandidat": {"modell": kandidat or {"tp": 27, "fp": 0, "fn": 1, "tn": 7}},
                           "zufall": {"modell": zufall or {"tp": 2, "fp": 0, "fn": 0, "tn": 33}}}}


MESSUNG = messung()
NIE_RICHTIG_NEGATIV = {"tp": 10**6, "fp": 0, "fn": 10**6, "tn": 0}  # PPV ~ 1, NPV ~ 0
NIE_RICHTIG_POSITIV = {"tp": 0, "fp": 10**6, "fn": 0, "tn": 10**6}  # PPV ~ 0, NPV ~ 1


def test_fehlklassifikation_nimmt_die_schicht_des_falls():
    # Pruefer M3: Schicht a wirft ihre Label-1-Faelle zu den uebrigen, Schicht b ist perfekt.
    # Vertauschte Schichten wuerden b-Faelle (1 bis 3 Tage) zu den uebrigen werfen: Abstand negativ.
    from ratsradar.export import bootstrap_fehlklassifikation
    faelle = [("a", 1, 100)] * 3 + [("b", 1, t) for t in (1, 2, 3)] + [("b", 0, t) for t in (10, 11, 12)]
    f = bootstrap_fehlklassifikation(faelle, {"a": NIE_RICHTIG_POSITIV, "b": FAST_PERFEKT}, ziehungen=300,
                                     startwert=2, prior=0.5)
    assert f["mitte"] > 0 and f["ziehungen_ohne_gruppe"] == 0


def test_fehlklassifikation_npv_wirkt_auf_label_0():
    # Pruefer M3: Label-0-Faelle in Schicht x werden Mobilitaet (NPV ~ 0). Mit PPV statt NPV blieben sie bei
    # den uebrigen und zoegen deren Median von 51 auf rund 25.
    from ratsradar.export import bootstrap_fehlklassifikation
    faelle = [("p", 1, t) for t in (1, 2, 3)] + [("p", 0, t) for t in (50, 51, 52)] + [("x", 0, 1)] * 3
    f = bootstrap_fehlklassifikation(faelle, {"p": FAST_PERFEKT, "x": NIE_RICHTIG_NEGATIV}, ziehungen=300,
                                     startwert=2, prior=0.5)
    assert f["mitte"] >= 45


def test_fehlklassifikation_export_schicht_filter_und_fallzahlen(tmp_path):
    # Pruefer M3: Muster-Faelle gehoeren zu "kandidat", Faelle ohne Durchlaufzeit fallen weg
    from ratsradar.export import _fehlklassifikation
    x = lambda muster, mob, tage: {"_muster": muster, "mobilitaet": mob, "durchlaufzeit_tage": tage}
    klass = ([x(True, 0, 1)] * 3 + [x(False, 1, t) for t in (1, 2, 3)] + [x(False, 0, t) for t in (50, 51, 52)]
             + [x(False, 1, None), x(True, 1, None)])
    (tmp_path / "messung.json").write_text(json.dumps(messung(kandidat=NIE_RICHTIG_NEGATIV, zufall=FAST_PERFEKT)),
                                           encoding="utf-8")
    f = _fehlklassifikation(klass, tmp_path, {"F"})
    # richtig: die drei Muster-Faelle (1 Tag) werden Mobilitaet, Abstand rund 50; vertauscht: negativ
    assert f["jeffreys"]["mitte"] >= 45
    assert f["fallzahlen"] == {"kandidat": {"label_1": 0, "label_0": 3}, "zufall": {"label_1": 3, "label_0": 3}}


@pytest.mark.parametrize("aenderung", [{"fassung": "ALT"}, {"staemme": ["radweg"]}])
def test_fehlklassifikation_nur_mit_passender_testmessung(tmp_path, aenderung):
    # Pruefer K3: alte PPV/NPV nicht still weiterverwenden
    from ratsradar.export import _fehlklassifikation
    (tmp_path / "messung.json").write_text(json.dumps(messung(**aenderung)), encoding="utf-8")
    with pytest.raises(ValueError):
        _fehlklassifikation([{"_muster": False, "mobilitaet": 1, "durchlaufzeit_tage": 1}], tmp_path, {"F"})


def test_fehlklassifikation_mit_fast_perfektem_modell_wie_ohne():
    # Gabriel, 08.12.2026: Intervall mit Klassifikationsfehler zusaetzlich ausweisen
    from ratsradar.export import bootstrap_fehlklassifikation
    faelle = [("zufall", 1, t) for t in (1, 2, 3, 4, 5)] + [("zufall", 0, t) for t in (10, 11, 12, 13, 14)]
    f = bootstrap_fehlklassifikation(faelle, {"zufall": FAST_PERFEKT}, ziehungen=500, startwert=3, prior=0.5)
    # Jede Ziehung liegt zwischen 10 - 5 und 14 - 1, wie ohne Fehler
    assert f["mitte"] == 9 and 5 <= f["ci95"][0] <= 9 <= f["ci95"][1] <= 13 and f["anteil_abstand_hoechstens_0"] == 0
    assert f == bootstrap_fehlklassifikation(faelle, {"zufall": FAST_PERFEKT}, ziehungen=500, startwert=3, prior=0.5)
    assert f["prior"] == 0.5 and f["ziehungen"] == 500 and f["startwert"] == 3


def test_fehlklassifikation_verwaessert_den_abstand():
    from ratsradar.export import bootstrap_fehlklassifikation
    faelle = [("a", 1, t) for t in range(1, 21)] + [("a", 0, t) for t in range(30, 70)]
    muenze = {"tp": 1000, "fp": 1000, "fn": 1000, "tn": 1000}  # Label ist reiner Zufall
    gut = bootstrap_fehlklassifikation(faelle, {"a": FAST_PERFEKT}, ziehungen=300, startwert=1, prior=1.0)
    schlecht = bootstrap_fehlklassifikation(faelle, {"a": muenze}, ziehungen=300, startwert=1, prior=1.0)
    assert schlecht["mitte"] < gut["mitte"] and schlecht["anteil_abstand_hoechstens_0"] > 0


def test_fehlklassifikation_prior_und_schicht_pruefen():
    from ratsradar.export import bootstrap_fehlklassifikation
    with pytest.raises(ValueError):
        bootstrap_fehlklassifikation([("a", 1, 1), ("a", 0, 2)], {"a": FAST_PERFEKT}, ziehungen=10, startwert=1, prior=0)
    with pytest.raises(KeyError):
        bootstrap_fehlklassifikation([("b", 1, 1), ("b", 0, 2)], {"a": FAST_PERFEKT}, ziehungen=10, startwert=1, prior=1)


def test_fehlklassifikation_im_export_nur_mit_messung(tmp_path, con_voll):
    schreibe(con_voll, tmp_path, "2026-12-13")
    assert json.loads((tmp_path / "kennzahlen.json").read_text(encoding="utf-8"))["bootstrap_mit_fehlklassifikation"] is None
    (tmp_path / "messung.json").write_text(json.dumps(MESSUNG), encoding="utf-8")
    schreibe(con_voll, tmp_path, "2026-12-13")
    k = json.loads((tmp_path / "kennzahlen.json").read_text(encoding="utf-8"))
    f = k["bootstrap_mit_fehlklassifikation"]
    assert list(f) == ["jeffreys", "gleichverteilt", "fallzahlen"] and f["jeffreys"]["prior"] == 0.5 and f["gleichverteilt"]["prior"] == 1.0
    assert f["jeffreys"]["referenz"] == "Referenzmodell X" and len(f["jeffreys"]["ci95"]) == 2
    # nur je eine Vorlage pro Gruppe: Ziehungen, in denen eine Gruppe leer wird, sind gezaehlt
    assert 0 < f["jeffreys"]["ziehungen_ohne_gruppe"] < f["jeffreys"]["ziehungen"]
    assert k["bootstrap_median_abstand"]["abstand"] == 2  # die Hauptzahl bleibt


def test_fehlklassifikation_zu_wenig_ziehungen_mit_beiden_gruppen():
    from ratsradar.export import bootstrap_fehlklassifikation
    nie_mob = {"tp": 0, "fp": 10**6, "fn": 0, "tn": 10**6}  # jedes Label wird praktisch sicher 0
    assert bootstrap_fehlklassifikation([("a", 1, 1), ("a", 0, 2)], {"a": nie_mob}, ziehungen=20, startwert=1,
                                        prior=0.5) is None


def test_gegenrechnung_mit_titel_muster_und_bootstrap(tmp_path, con_voll):
    # Vorlage 2 (Modell: keine Mobilitaet, 12 Tage) bekommt einen Muster-Titel, Vorlage 0 (Modell: Mobilitaet) nicht
    con_voll.execute("update vorlage set titel = 'Radweg an der Musterstrasse' where oparl_id like '%/2'")
    schreibe(con_voll, tmp_path, "2026-12-13")
    k = json.loads((tmp_path / "kennzahlen.json").read_text(encoding="utf-8"))
    g = k["gegenrechnung_titel_muster"]["durchlaufzeit_tage"]
    assert (g["mobilitaet"]["n"], g["mobilitaet"]["median"]) == (1, 12)
    assert (g["nicht_mobilitaet"]["n"], g["nicht_mobilitaet"]["median"]) == (1, 10)
    b = k["bootstrap_median_abstand"]
    assert b["abstand"] == 2 and b["ziehungen"] > 0 and b["startwert"] == 20261204 and len(b["ci95"]) == 2
    assert "Radweg" not in (tmp_path / "kennzahlen.json").read_text(encoding="utf-8")
    assert "Radweg" not in (tmp_path / "vorlagen.csv").read_text(encoding="utf-8")


def test_ausgeschlossene_vorlagentypen_werden_gezaehlt(tmp_path, con_voll):
    schreibe_vorlagen(con_voll, {"data": [vorlage(97, typ=None), vorlage(96, "2019-05-05", typ="Anfrage")]})
    schreibe(con_voll, tmp_path, "2026-12-05")
    k = json.loads((tmp_path / "kennzahlen.json").read_text(encoding="utf-8"))
    # nur im Zeitraum: Petition (98) und Vorlage ohne Typ (97); 96 liegt vor dem Zeitraum
    assert k["ausgeschlossene_vorlagentypen"] == {"Petition": 1, "ohne Typ": 1}


def test_ausgeschlossene_typen_ohne_fraktions_und_bezirksnamen():
    from ratsradar.export import ausgeschlossene_typen
    con = verbinde(":memory:")
    typen = ["mündliche Anfrage Team X", "mündliche Anfrage SPD", "Anfrage/-n des Stadtbezirksbeirates Cotta",
             "Vorschlagsrecht SBR Neustadt", "Vorschlagsrecht SBR Pieschen", "Infovorlage"]
    schreibe_vorlagen(con, {"data": [vorlage(i, typ=t) for i, t in enumerate(typen)]})
    assert ausgeschlossene_typen(con) == {"Vorschlagsrecht SBR": 2, "mündliche Anfrage": 2,
                                          "Anfrage/-n des Stadtbezirksbeirates": 1, "Infovorlage": 1}


def test_unbekannter_ausgeschlossener_typ_geht_ohne_namen_in_den_export():
    from ratsradar.export import ausgeschlossene_typen
    con = verbinde(":memory:")
    schreibe_vorlagen(con, {"data": [vorlage(1, typ="Stellungnahme Max Mustermann"), vorlage(2, typ=""),
                                     vorlage(3, typ="Petition")]})
    assert ausgeschlossene_typen(con) == {"Petition": 1, "ohne Typ": 1, "sonstiger Typ": 1}


TYPEN_ROH = ["Vorlage", "Vorlage OB", "Vorlage VOB", "Vorlage VOL", "Vorlage VOF/Konzession",
             "Vorlage B-/VB-Pläne/FNP-Änderungen", "Vorlage STB Neustadt", "Vorlage OS Schönfeld-Weißig",
             "Vorlage Neuartig", "EILT-Vorlage", "EILT-Vorlage OB", "Antrag", "Antrag CDU", "Antrag Team X",
             "Antrag Ortschaft Weixdorf", "Antrag SBR Leuben", "Antrag einer Gruppe von Stadträten"]


@pytest.mark.parametrize("roh, kurz", [
    ("Antrag Team X", "Antrag"), ("Antrag CDU", "Antrag"), ("Antrag einer Gruppe von Stadträten", "Antrag"),
    ("Antrag Ortschaft Weixdorf", "Antrag Ortschaft"), ("Antrag SBR Leuben", "Antrag SBR"),
    ("Vorlage STB Neustadt", "Vorlage STB"), ("Vorlage OS Schönfeld-Weißig", "Vorlage OS"),
    ("Vorlage VOB", "Vorlage VOB"), ("Vorlage VOL", "Vorlage VOL"), ("Vorlage OB", "Vorlage OB"),
    ("Vorlage B-/VB-Pläne/FNP-Änderungen", "Vorlage B-/VB-Pläne/FNP-Änderungen"),
    ("Vorlage Neuartig", "Vorlage sonstige"), ("EILT-Vorlage OB", "EILT-Vorlage"),
    ("Vorlage STB", "Vorlage STB"), ("Vorlage OS", "Vorlage OS"), ("Antrag Ortschaft", "Antrag Ortschaft"),
    ("Antrag SBR", "Antrag SBR"),
])
def test_csv_typ_kuerzt_auf_oberbegriffe(roh, kurz):
    from ratsradar.export import csv_typ
    assert csv_typ(roh) == kurz


def test_csv_typ_ausserhalb_des_umfangs_ist_klarer_fehler():
    from ratsradar.export import csv_typ
    with pytest.raises(ValueError, match="Vorlagentyp"):
        csv_typ("Petition")


def test_csv_typ_erhaelt_die_gruppe():
    from ratsradar.export import csv_typ, gruppe
    for t in TYPEN_ROH:
        assert gruppe(csv_typ(t)) == gruppe(t), t


def test_csv_traegt_gekuerzten_typ(tmp_path, con_voll):
    schreibe_vorlagen(con_voll, {"data": [vorlage(50, typ="Antrag Team X")]})
    schreibe(con_voll, tmp_path, "2026-12-05")
    typen = {r["vorlagentyp"] for r in csv.DictReader(open(tmp_path / "vorlagen.csv", encoding="utf-8"))}
    assert "Antrag" in typen and not any("Team" in t for t in typen)


def test_echter_export_traegt_nur_oberbegriffe():
    from ratsradar import config
    from ratsradar.export import CSV_TYPEN
    pfad = config.EXPORT / "vorlagen.csv"
    if not pfad.exists():
        pytest.skip("Export fehlt")
    typen = {r["vorlagentyp"] for r in csv.DictReader(open(pfad, encoding="utf-8"))}
    assert typen <= set(CSV_TYPEN), sorted(typen - set(CSV_TYPEN))


def test_kennzahlen_werte(tmp_path, con_voll):
    schreibe(con_voll, tmp_path, "2026-12-13")
    k = json.loads((tmp_path / "kennzahlen.json").read_text(encoding="utf-8"))
    # Vorlagen 0 und 2 beschlossen am 11. und 13.01. (10 und 12 Tage), 1 und 3 nur vertagt
    assert k["durchlaufzeit_tage"]["gesamt"]["n"] == 2 and k["durchlaufzeit_tage"]["gesamt"]["median"] == 11
    assert k["ergebnisse"] == {"beschlossen": 2, "offen": 2}
    assert k["anteil_mit_vertagung"] == 0.5
    assert k["mobilitaet"]["anzahl"] == 2 and k["anteil_ohne_volltext"] == 0.25
    assert k["modell"]["summe_tokens_ein"] == 4000 and k["modell"]["mittel_sekunden"] == 2.0
