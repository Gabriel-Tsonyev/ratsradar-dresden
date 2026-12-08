import json

import pytest

from ratsradar import config

README = config.WURZEL / "README.md"
KENN = config.EXPORT / "kennzahlen.json"
MESS = config.EXPORT / "messung.json"

pytestmark = pytest.mark.skipif(not (README.exists() and KENN.exists() and MESS.exists()),
                                reason="README oder Export fehlt")


def de(x: float, stellen: int = 2) -> str:
    return f"{x:.{stellen}f}".replace(".", ",")


def tausend(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def test_readme_zahlen_stammen_aus_export():
    seite = README.read_text(encoding="utf-8")
    k = json.loads(KENN.read_text(encoding="utf-8"))
    assert k["stand_datum"] in seite and tausend(k["vorlagen_im_umfang"]) in seite


def test_befund_und_messwerte_wie_im_export():
    seite = README.read_text(encoding="utf-8")
    k = json.loads(KENN.read_text(encoding="utf-8"))
    m = json.loads(MESS.read_text(encoding="utf-8"))
    d = k["durchlaufzeit_tage"]
    erwartet = [
        f"{d['mobilitaet']['median']:g} Tage", f"{d['nicht_mobilitaet']['median']:g} Tage",
        f"n = {d['mobilitaet']['n']}", f"n = {tausend(d['nicht_mobilitaet']['n'])}",
        str(k["mobilitaet"]["anzahl"]),
        de(m["modell"]["gesamt"]["precision"]), de(m["modell"]["gesamt"]["recall"]),
        de(m["titel_muster"]["gesamt"]["precision"]), de(m["titel_muster"]["gesamt"]["recall"]),
        de(m["modell"]["gesamt"]["recall_95"][0]), de(m["titel_muster"]["gesamt"]["precision_95"][0]),
        f"n = {m['fallzahl_test']}", de(k["modell"]["mittel_sekunden"]),
        de(k["modell"]["mittel_kosten_usd"], 4), tausend(k["modell"]["mittel_tokens_ein"]),
        m["prompt_fassung"],
    ]
    for g, w in k["durchlaufzeit_je_gruppe"].items():
        erwartet += [f"{w['mobilitaet']['median']:g}", f"{w['nicht_mobilitaet']['median']:g}"]
    fehlt = [e for e in erwartet if e not in seite]
    assert not fehlt, fehlt


def test_readme_nennt_ausschluss_unplausibler_daten():
    seite = README.read_text(encoding="utf-8")
    k = json.loads(KENN.read_text(encoding="utf-8"))
    assert f"{k['datum_nach_sitzung']} Vorlagen" in seite and "vor dem Vorlagendatum" in seite
    assert f"{k['ausgeschlossen_datum_nach_sitzung']} davon" in seite


def test_readme_beschreibt_ende_der_durchlaufzeit_wie_der_code():
    # Review 1g: Code nimmt die letzte Beratung mit Ergebnis ausser Vertagung, nicht die abschliessende
    seite = README.read_text(encoding="utf-8")
    assert "abschließenden Beratung" not in seite and "Ende der Durchlaufzeit" in seite
    assert "noch laufen" in seite


def test_readme_verspricht_keine_volle_nachrechnung_aus_der_tabelle():
    seite = README.read_text(encoding="utf-8")
    assert "alle Zahlen dieser Seite" not in seite
    absatz = next(a for a in seite.split("\n\n") if "export/vorlagen.csv](export/vorlagen.csv) enthält" in a)
    assert "Mediane der Durchlaufzeit" in absatz and "Bootstrap-Intervall" in absatz


def test_readme_beschreibt_gekuerzten_vorlagentyp():
    seite = README.read_text(encoding="utf-8")
    assert "Vorlagentyp als Oberbegriff" in seite and "ohne Antragsteller" in seite
    assert "auch je Vorlagengruppe" in seite


def test_readme_nennt_ende_ausser_vertagung_im_befund():
    befund = README.read_text(encoding="utf-8").split("## Befund", 1)[1].split("\n\n")[1]
    assert "außer Vertagung" in befund


def test_readme_nennt_muster_in_der_zufallsschicht():
    # Gegenleser 06.12.2026: Muster-Recall ist durch die Ziehung nach dem Muster beguenstigt
    seite = README.read_text(encoding="utf-8")
    z = json.loads(MESS.read_text(encoding="utf-8"))["je_schicht"]["zufall"]
    mu, mo = z["titel_muster"], z["modell"]
    erwartet = [f"n = {mu['n']}", f"{mu['tp']} von {mu['tp'] + mu['fn']}", f"{mo['tp']} von {mo['tp'] + mo['fn']}",
                "nach genau diesem Muster gezogen"]
    fehlt = [e for e in erwartet if e not in seite]
    assert not fehlt, fehlt


def test_readme_behauptet_keinen_plenarbeschluss():
    # Gegenleser 06.12.2026: gemessen wird die letzte Beratung mit Ergebnis in irgendeinem Gremium
    seite = README.read_text(encoding="utf-8")
    assert "durch den Dresdner Stadtrat" not in seite and "pass the council" not in seite
    assert "Ratsgremien" in seite


def test_pyproject_behauptet_keine_handlabels():
    text = (config.WURZEL / "pyproject.toml").read_text(encoding="utf-8")
    assert "handgelabelt" not in text and "gegen Referenz-Labels eines zweiten Modells" in text


def test_readme_nennt_gegenrechnung_und_bootstrap_wie_im_export():
    seite = README.read_text(encoding="utf-8")
    k = json.loads(KENN.read_text(encoding="utf-8"))
    g = k["gegenrechnung_titel_muster"]["durchlaufzeit_tage"]
    b = k["bootstrap_median_abstand"]
    erwartet = [f"{g['mobilitaet']['median']:g} Tage", f"{g['nicht_mobilitaet']['median']:g} Tage",
                f"n = {g['mobilitaet']['n']}", f"n = {tausend(g['nicht_mobilitaet']['n'])}",
                f"{b['abstand']:g} Tage", f"{b['ci95'][0]:g} bis {b['ci95'][1]:g} Tage",
                f"{tausend(b['ziehungen'])} Ziehungen", str(b["startwert"]), "lokalen SQLite"]
    fehlt = [e for e in erwartet if e not in seite]
    assert not fehlt, fehlt


def test_readme_nennt_bootstrap_je_gruppe_und_typmix_wie_im_export():
    # Gabriel, 07.12.2026: Typmix zusaetzlich ausweisen, Hauptzahl bleibt
    seite = README.read_text(encoding="utf-8")
    k = json.loads(KENN.read_text(encoding="utf-8"))
    g = lambda x: f"{x:g}".replace(".", ",")
    erwartet = []
    je = k["durchlaufzeit_je_gruppe"]
    for name, b in k["bootstrap_je_gruppe"].items():
        if b:
            n = f"{tausend(je[name]['mobilitaet']['n'])} / {tausend(je[name]['nicht_mobilitaet']['n'])}"
            erwartet += [f"| {name} | {n} | {g(b['abstand'])} | {g(b['ci95'][0])} bis {g(b['ci95'][1])} |"]
    t = k["bootstrap_typmix_bereinigt"]
    erwartet += [f"{g(t['abstand'])} Tage", f"{g(t['ci95'][0])} bis {g(t['ci95'][1])} Tage", "Typmix"]
    for a in k["bootstrap_typmix_andere_gewichte"].values():
        erwartet += [f"{g(a['abstand'])} Tage ({g(a['ci95'][0])} bis {g(a['ci95'][1])})"]
    # Zaehlwerte des Typmix-Satzes (Pruefer K3)
    v, d = je["Vergabe (VOB/VOL)"], k["durchlaufzeit_tage"]
    erwartet += [f"{v['mobilitaet']['n']} von {d['mobilitaet']['n']}",
                 f"{v['nicht_mobilitaet']['n']} von {tausend(d['nicht_mobilitaet']['n'])}"]
    fehlt = [e for e in erwartet if e not in seite]
    assert not fehlt, fehlt
    # Aussagen des Absatzes muessen zu den Werten passen
    alle = [t, *k["bootstrap_typmix_andere_gewichte"].values()]
    assert "schließt 0 in allen drei Gewichtungen aus" in seite and all(x["ci95"][0] > 0 for x in alle)
    assert "etwas kleiner" in seite and all(x["abstand"] < k["bootstrap_median_abstand"]["abstand"] for x in alle)
    assert "günstigste" in seite and t["abstand"] == max(x["abstand"] for x in alle)
    quote = (v["mobilitaet"]["n"] / d["mobilitaet"]["n"]) / (v["nicht_mobilitaet"]["n"] / d["nicht_mobilitaet"]["n"])
    assert "fast doppelt so häufig" in seite and 1.8 <= quote < 2.0
    # Die Hauptzahl zieht Mobilitaet und uebrige getrennt, nicht je Vorlagengruppe
    assert "je Gruppe getrennt gezogen" not in seite and "Mobilität und übrige getrennt gezogen" in seite


def test_readme_nennt_intervall_mit_klassifikationsfehler_wie_im_export():
    # Gabriel, 08.12.2026: Klassifikationsfehler zusaetzlich ausweisen, Hauptzahl bleibt
    seite = README.read_text(encoding="utf-8")
    k = json.loads(KENN.read_text(encoding="utf-8"))
    m = json.loads(MESS.read_text(encoding="utf-8"))
    f = k["bootstrap_mit_fehlklassifikation"]
    g = lambda x: f"{x:g}".replace(".", ",")
    j, u = f["jeffreys"], f["gleichverteilt"]
    erwartet = [f"Mitte bei {g(j['mitte'])} Tagen", f"{g(j['ci95'][0])} bis {g(j['ci95'][1])} Tagen",
                f"bei {g(u['mitte'])} Tagen, {g(u['ci95'][0])} bis {g(u['ci95'][1])} Tage", "Jeffreys-Prior",
                "kein Mensch", "Opus 5.5", "Simulationsintervall", "nicht von der Durchlaufzeit abhängen",
                "stammt aus dem Prior"]
    z, n = m["je_schicht"]["zufall"]["modell"], f["fallzahlen"]["zufall"]
    erwartet += [f"nur {z['tp'] + z['fn']} Testfälle mit Label Mobilität",
                 f"{n['label_1']} Mobilitätslabels mit Durchlaufzeit",
                 f"{z['tn'] + z['fp']} Testfälle ohne Mobilität die {tausend(n['label_0'])} übrigen Labels",
                 f"im Test nur {m['modell']['ohne_volltext']['n']} solche Vorlage"]
    # "keinen Fehler" in der Schicht ohne Muster muss stimmen
    assert z["fp"] == 0 and z["fn"] == 0
    fehlt = [e for e in erwartet if e not in seite]
    assert not fehlt, fehlt
    assert "opus-5-5" in j["referenz"] and "kein Mensch" in j["referenz"]
    assert "schließt 0 in beiden Fällen aus" in seite and j["ci95"][0] > 0 and u["ci95"][0] > 0
    assert "verkleinert Fehlklassifikation den Abstand" in seite
    assert j["mitte"] < k["bootstrap_median_abstand"]["abstand"] and u["mitte"] < k["bootstrap_median_abstand"]["abstand"]
    assert j["ziehungen_ohne_gruppe"] == 0 and u["ziehungen_ohne_gruppe"] == 0


def test_readme_ohne_agent_etikett_und_ohne_gedankenstriche():
    seite = README.read_text(encoding="utf-8")
    assert "Agent" not in seite and "–" not in seite and "—" not in seite


def test_readme_nennt_schwelle_vor_der_messung():
    seite = README.read_text(encoding="utf-8")
    m = json.loads(MESS.read_text(encoding="utf-8"))
    assert "seit dem ersten Commit (2026-12-04)" in seite and f"Test-Satz ({m['stand']})" in seite


def test_readme_nennt_zeichengrenze_wie_config():
    assert f"{tausend(config.MAX_ZEICHEN)} Zeichen" in README.read_text(encoding="utf-8")


def test_readme_sagt_eindeutig_was_null_fehler_heisst():
    seite = README.read_text(encoding="utf-8")
    k = json.loads(KENN.read_text(encoding="utf-8"))
    assert "Aufrufe, 0 Fehler" not in seite
    assert f"{tausend(k['modell']['aufrufe'])} klassifizierte Vorlagen" in seite
    assert f"im Endstand bei {k['klassifikation_fehler'] or 'keiner'} ein Fehler" in seite
    assert "Untergrenze" in seite and "`modell.aufrufe`" in seite


def test_readme_nennt_den_zweiten_versuch():
    from ratsradar.klassifikation import VERSUCHE
    seite = README.read_text(encoding="utf-8")
    assert VERSUCHE == 2
    assert "ein Aufruf je Vorlage, bei Fehler ein zweiter" in seite and "one retry on error" in seite
    assert "gezogenen PDF-Textes" in seite


def test_readme_nennt_ausgeschlossene_typen_aus_dem_export():
    seite = README.read_text(encoding="utf-8")
    a = json.loads(KENN.read_text(encoding="utf-8"))["ausgeschlossene_vorlagentypen"]
    assert f"{sum(a.values())} Vorlagen anderer Typen" in seite and "ausgeschlossene_vorlagentypen" in seite


def test_readme_nennt_plattform_und_python_fuers_nachstellen():
    seite = README.read_text(encoding="utf-8")
    assert "nur unter Windows" in seite and "Python 3.14" in seite and ".venv/bin/pip" in seite


def test_readme_nennt_referenz_offen():
    seite = README.read_text(encoding="utf-8")
    assert "Opus 5.5" in seite and "keine menschlichen Labels" in seite


def test_readme_legt_abstimmung_auf_referenz_und_gewichtung_offen():
    seite = README.read_text(encoding="utf-8")
    assert "Fassung 1" in seite and "auf die Referenz hin abgestimmt" in seite
    assert "ungewichtet" in seite and "nicht auf alle Vorlagen hochrechenbar" in seite
