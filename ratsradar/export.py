"""Oeffentliche Tabelle je Vorlage und Kennzahlen. Keine Titel, keine Texte, keine Namen.

Aufruf: python -m ratsradar.export <stand_datum JJJJ-MM-TT>  -> export/vorlagen.csv, export/kennzahlen.json
"""
import csv
import json
import random
import statistics
import sys
from collections import Counter
from pathlib import Path

from . import config, db
from .kennzahlen import je_vorlage
from .muster import TITEL_MUSTER, ist_kandidat

SPALTEN = ["oparl_id", "datum", "vorlagentyp", "mobilitaet", "unterthema", "ohne_volltext",
           "durchlaufzeit_tage", "anzahl_gremien", "vertagungen", "ergebnis"]


def _verteilung(werte: list[int]) -> dict:
    if not werte:
        return {"n": 0, "median": None, "q1": None, "q3": None}
    q = statistics.quantiles(werte, n=4, method="inclusive") if len(werte) > 1 else [werte[0]] * 3
    return {"n": len(werte), "median": statistics.median(werte), "q1": q[0], "q3": q[2]}


def zeilen(con) -> list[dict]:
    vorlagen = con.execute("""
        select v.oparl_id, v.datum, v.vorlagentyp, k.mobilitaet, k.unterthema, k.ohne_volltext, k.fehler,
               k.sekunden, k.tokens_ein, k.tokens_aus, k.kosten_usd, k.vorlage_id is not null, k.kennzeichen, v.titel
        from vorlage v left join klasse k on k.vorlage_id = v.oparl_id
        where v.im_umfang = 1 and v.datum between ? and ? order by v.datum, v.oparl_id""",
                           (config.ZEITRAUM_VON, config.ZEITRAUM_BIS)).fetchall()
    beratungen: dict[str, list[dict]] = {}
    for vid, beginn, gremium, rolle, ergebnis in con.execute("""
            select b.vorlage_id, s.beginn, b.gremium_id, b.rolle, t.ergebnis from beratung b
            left join top t on t.oparl_id = b.top_id left join sitzung s on s.oparl_id = b.sitzung_id"""):
        beratungen.setdefault(vid, []).append({"beginn": beginn, "gremium_id": gremium, "rolle": rolle, "ergebnis": ergebnis})
    aus = []
    for (vid, datum, typ, mob, ut, ohne, fehler, sek, tin, tout, kosten, klassifiziert, kennzeichen, titel) in vorlagen:
        k = je_vorlage(datum, beratungen.get(vid, []))
        aus.append({"oparl_id": vid, "datum": datum, "vorlagentyp": typ,
                    "mobilitaet": "" if mob is None or fehler else mob, "unterthema": "" if fehler else (ut or ""),
                    "ohne_volltext": "" if ohne is None else ohne, **k,
                    "_fehler": bool(fehler), "_klassifiziert": bool(klassifiziert),
                    "_sek": sek, "_tin": tin, "_tout": tout, "_kosten": kosten, "_kennzeichen": kennzeichen or "text",
                    "_muster": ist_kandidat(titel)})  # nur die Klasse, der Titel bleibt in der SQLite
    return aus


def bootstrap_median_abstand(mob: list, rest: list, *, ziehungen: int, startwert: int) -> dict:
    """Abstand median(rest) - median(mob) mit 95-%-Perzentil-Intervall.

    Je Ziehung erst die uebrigen, dann die Mobilitaetsvorlagen mit Zuruecklegen ziehen, jede Gruppe in ihrer Groesse.
    Mit den Listen in der Reihenfolge von export/vorlagen.csv aus der Tabelle nachrechenbar.
    """
    r = random.Random(startwert)
    abstaende = [statistics.median(r.choices(rest, k=len(rest))) - statistics.median(r.choices(mob, k=len(mob)))
                 for _ in range(ziehungen)]
    q = statistics.quantiles(abstaende, n=40, method="inclusive")
    return {"abstand": statistics.median(rest) - statistics.median(mob), "ci95": [q[0], q[-1]],
            "ziehungen": ziehungen, "startwert": startwert,
            "methode": "Perzentil 2,5/97,5; je Ziehung erst uebrige, dann Mobilitaet, mit Zuruecklegen"}


# Vorlagentyp in der CSV nur als Oberbegriff (Gabriel, 07.12.2026): ohne Antragsteller (Fraktion, Gruppe,
# Gremium) und ohne Stadtbezirk oder Ortschaft. Positivliste, jeder unbekannte Zusatz faellt weg.
# gruppe() bleibt aus dem Oberbegriff ableitbar (Test test_csv_typ_erhaelt_die_gruppe).
OHNE_ZUSATZ = ("Vorlage", "Vorlage OB", "Vorlage VOB", "Vorlage VOL", "Vorlage VOF/Konzession",
               "Vorlage B-/VB-Pläne/FNP-Änderungen", "EILT-Vorlage", "Antrag",
               "Vorlage STB", "Vorlage OS", "Antrag Ortschaft", "Antrag SBR")
PRAEFIXE = (("Vorlage STB ", "Vorlage STB"), ("Vorlage OS ", "Vorlage OS"), ("Antrag Ortschaft ", "Antrag Ortschaft"),
            ("Antrag SBR ", "Antrag SBR"), ("EILT-Vorlage", "EILT-Vorlage"), ("Antrag", "Antrag"),
            ("Vorlage", "Vorlage sonstige"))
CSV_TYPEN = tuple(dict.fromkeys([*OHNE_ZUSATZ, *(kurz for _, kurz in PRAEFIXE)]))


def csv_typ(vorlagentyp: str) -> str:
    if vorlagentyp in OHNE_ZUSATZ:
        return vorlagentyp
    for praefix, kurz in PRAEFIXE:
        if vorlagentyp.startswith(praefix):
            return kurz
    raise ValueError(f"Vorlagentyp ausserhalb des Umfangs: {vorlagentyp!r}")


def gruppe(vorlagentyp: str) -> str:
    if vorlagentyp in ("Vorlage VOB", "Vorlage VOL"):
        return "Vergabe (VOB/VOL)"
    return "Antrag" if vorlagentyp.startswith("Antrag") else "sonstige Vorlage"


GRUPPEN = ("Vergabe (VOB/VOL)", "sonstige Vorlage", "Antrag")


GEWICHTE = {"mobilitaet": lambda mob, rest: len(mob), "uebrige": lambda mob, rest: len(rest),
            "alle": lambda mob, rest: len(mob) + len(rest)}


def bootstrap_typmix(zellen: dict[str, tuple[list, list]], *, ziehungen: int, startwert: int,
                     gewicht: str = "mobilitaet") -> dict | None:
    """Typmix-bereinigter Abstand: je Gruppe median(rest) - median(mob), gewichtet mit der Zahl der
    Mobilitaetsvorlagen der Gruppe (gewicht="mobilitaet"), der uebrigen oder aller.
    zellen: Gruppe -> (mob, rest). Gruppen ohne mob oder ohne rest fallen weg, die Gewichte zeigen, welche blieben.

    Je Ziehung die Gruppen in der Reihenfolge von zellen, je Gruppe erst uebrige, dann Mobilitaet, mit Zuruecklegen.
    """
    if gewicht not in GEWICHTE:
        raise ValueError(f"unbekanntes Gewicht: {gewicht!r}")
    gew = {g: GEWICHTE[gewicht](mob, rest) for g, (mob, rest) in zellen.items() if mob and rest}
    if not gew:
        return None
    summe = sum(gew.values())

    def abstand(zieh) -> float:
        return sum(w * (statistics.median(zieh(zellen[g][1])) - statistics.median(zieh(zellen[g][0])))
                   for g, w in gew.items()) / summe

    r = random.Random(startwert)
    abstaende = [abstand(lambda xs: r.choices(xs, k=len(xs))) for _ in range(ziehungen)]
    q = statistics.quantiles(abstaende, n=40, method="inclusive")
    return {"abstand": round(abstand(lambda xs: xs), 1), "ci95": [round(q[0], 1), round(q[-1], 1)],
            "gewichte": gew, "ziehungen": ziehungen, "startwert": startwert,
            "methode": f"Abstand je Vorlagengruppe, Gewicht {gewicht} (Zahl der Vorlagen je Gruppe); "
                       "Perzentil 2,5/97,5; je Ziehung Gruppen in fester Reihenfolge, je Gruppe erst uebrige, "
                       "dann Mobilitaet, mit Zuruecklegen"}


def bootstrap_fehlklassifikation(faelle: list[tuple[str, int, int]], schichten: dict[str, dict], *, ziehungen: int,
                                 startwert: int, prior: float) -> dict | None:
    """Abstand median(rest) - median(mob) mit Klassifikationsfehler (probabilistische Bias-Analyse).

    faelle: (Schicht, Modell-Label 0/1, Durchlaufzeit). schichten: Schicht -> {tp, fp, fn, tn} der Testmessung.
    Je Ziehung: PPV je Schicht aus Beta(tp + prior, fp + prior), dann NPV je Schicht aus Beta(tn + prior, fn + prior),
    beides in der Reihenfolge von schichten; dann je Fall in Listenreihenfolge ein Zufallswert (Label 1 bleibt 1
    mit PPV, Label 0 wird 1 mit 1 - NPV); dann erst uebrige, dann Mobilitaet mit Zuruecklegen ziehen.
    """
    if prior <= 0:
        raise ValueError(f"prior muss groesser 0 sein: {prior!r}")
    r = random.Random(startwert)
    abstaende, leer = [], 0
    for _ in range(ziehungen):
        ppv = {s: r.betavariate(c["tp"] + prior, c["fp"] + prior) for s, c in schichten.items()}
        npv = {s: r.betavariate(c["tn"] + prior, c["fn"] + prior) for s, c in schichten.items()}
        mob, rest = [], []
        for s, label, tage in faelle:
            wahr = r.random() < ppv[s] if label == 1 else r.random() >= npv[s]
            (mob if wahr else rest).append(tage)
        if not mob or not rest:  # Ziehung ohne eine der Gruppen: kein Abstand, gezaehlt statt verworfen
            leer += 1
            continue
        abstaende.append(statistics.median(r.choices(rest, k=len(rest))) - statistics.median(r.choices(mob, k=len(mob))))
    if len(abstaende) < 2:
        return None
    q = statistics.quantiles(abstaende, n=40, method="inclusive")
    return {"mitte": statistics.median(abstaende), "ci95": [q[0], q[-1]],
            "anteil_abstand_hoechstens_0": round(sum(a <= 0 for a in abstaende) / len(abstaende), 4),
            "prior": prior, "ziehungen": ziehungen, "ziehungen_ohne_gruppe": leer, "startwert": startwert,
            "methode": "Simulationsintervall (Perzentil 2,5/97,5) und Median der Ziehungen; je Ziehung PPV und NPV "
                       "je Schicht aus Beta-Posterior der Testmessung, Labels unabhaengig von der Durchlaufzeit neu "
                       "gewuerfelt, dann erst uebrige, dann Mobilitaet, mit Zuruecklegen; nicht aus vorlagen.csv "
                       "nachrechenbar, die Schicht haengt am Titel (nur lokale SQLite)"}


def _fehlklassifikation(klass: list[dict], ordner: Path, fassungen: set) -> dict | None:
    """Liest messung.json aus dem Exportordner (Ausgabe von messung.py); fehlt sie, None."""
    pfad = ordner / "messung.json"
    if not pfad.exists():
        return None
    mess = json.loads(pfad.read_text(encoding="utf-8"))
    # Pruefer 08.12.2026: PPV/NPV gelten nur fuer dieselbe Klassifikation und dieselbe Schichtung
    if mess["titel_muster_staemme"] != list(TITEL_MUSTER):
        raise ValueError("messung.json passt nicht zu TITEL_MUSTER, Testmessung neu laufen lassen")
    if fassungen != {mess["prompt_fassung"]}:
        raise ValueError(f"Klassifikation mit Fassung {sorted(fassungen)}, Testmessung mit {mess['prompt_fassung']}")
    schichten = {s: v["modell"] for s, v in mess["je_schicht"].items()}
    # Schicht wie in der Testziehung: Kandidat = Titel-Muster trifft (stichprobe.py, messung.py).
    # Die Testmessung zaehlt Modellfehler als Falschvorhersage, hier fehlen Fehler-Zeilen; ohne Wirkung,
    # solange klassifikation_fehler und modell_fehler 0 sind.
    faelle = [("kandidat" if x["_muster"] else "zufall", x["mobilitaet"], x["durchlaufzeit_tage"])
              for x in klass if x["durchlaufzeit_tage"] is not None]
    aus = {}
    for name, prior in (("jeffreys", 0.5), ("gleichverteilt", 1.0)):
        b = bootstrap_fehlklassifikation(faelle, schichten, ziehungen=config.BOOTSTRAP_ZIEHUNGEN,
                                         startwert=config.STARTWERT, prior=prior)
        aus[name] = b and {**b, "referenz": mess["label_quelle"]}
    aus["fallzahlen"] = {s: {"label_1": sum(f[0] == s and f[1] == 1 for f in faelle),
                             "label_0": sum(f[0] == s and f[1] == 0 for f in faelle)} for s in schichten}
    return aus


def _zellen(klass: list[dict]) -> dict[str, tuple[list, list]]:
    mit = [x for x in klass if x["durchlaufzeit_tage"] is not None]
    return {g: ([x["durchlaufzeit_tage"] for x in mit if gruppe(x["vorlagentyp"]) == g and x["mobilitaet"] == 1],
                [x["durchlaufzeit_tage"] for x in mit if gruppe(x["vorlagentyp"]) == g and x["mobilitaet"] == 0])
            for g in GRUPPEN}


def _bootstrap_je_gruppe(klass: list[dict]) -> dict:
    return {g: bootstrap_median_abstand(mob, rest, ziehungen=config.BOOTSTRAP_ZIEHUNGEN, startwert=config.STARTWERT)
            if mob and rest else None for g, (mob, rest) in _zellen(klass).items()}


def _je_gruppe(klass: list[dict], feld: str = "mobilitaet") -> dict:
    aus = {}
    for g in GRUPPEN:
        teil = [x for x in klass if gruppe(x["vorlagentyp"]) == g and x["durchlaufzeit_tage"] is not None]
        aus[g] = {"mobilitaet": _verteilung([x["durchlaufzeit_tage"] for x in teil if x[feld] == 1]),
                  "nicht_mobilitaet": _verteilung([x["durchlaufzeit_tage"] for x in teil if x[feld] == 0])}
    return aus


def _bootstrap(klass: list[dict]) -> dict | None:
    mit = [x for x in klass if x["durchlaufzeit_tage"] is not None]
    mob = [x["durchlaufzeit_tage"] for x in mit if x["mobilitaet"] == 1]
    rest = [x["durchlaufzeit_tage"] for x in mit if x["mobilitaet"] == 0]
    if not mob or not rest:
        return None
    return bootstrap_median_abstand(mob, rest, ziehungen=config.BOOTSTRAP_ZIEHUNGEN, startwert=config.STARTWERT)


def _gegenrechnung_muster(z: list[dict]) -> dict:
    mit = [x for x in z if x["durchlaufzeit_tage"] is not None]
    return {"durchlaufzeit_tage": {
                "mobilitaet": _verteilung([x["durchlaufzeit_tage"] for x in mit if x["_muster"]]),
                "nicht_mobilitaet": _verteilung([x["durchlaufzeit_tage"] for x in mit if not x["_muster"]])},
            "durchlaufzeit_je_gruppe": _je_gruppe(mit, "_muster"),
            "hinweis": "Klasse aus dem Titel-Muster (ratsradar/muster.py), Titel nur in der lokalen SQLite"}


def kennzahlen(z: list[dict], stand_datum: str) -> dict:
    klass = [x for x in z if x["_klassifiziert"] and not x["_fehler"]]
    mob = [x for x in klass if x["mobilitaet"] == 1]
    lauf = [x for x in z if x["_klassifiziert"]]
    n = len(z)
    return {
        "stand_datum": stand_datum,
        "zeitraum": {"von": config.ZEITRAUM_VON, "bis": config.ZEITRAUM_BIS},
        "vorlagen_im_umfang": n,
        "durchlaufzeit_tage": {
            "gesamt": _verteilung([x["durchlaufzeit_tage"] for x in z if x["durchlaufzeit_tage"] is not None]),
            "mobilitaet": _verteilung([x["durchlaufzeit_tage"] for x in mob if x["durchlaufzeit_tage"] is not None]),
            "nicht_mobilitaet": _verteilung([x["durchlaufzeit_tage"] for x in klass
                                             if x["mobilitaet"] == 0 and x["durchlaufzeit_tage"] is not None]),
        },
        "durchlaufzeit_je_gruppe": _je_gruppe(klass),
        "datum_nach_sitzung": sum(x["datum_nach_sitzung"] for x in z),
        # nur die, die sonst eine Durchlaufzeit haetten (offene haben ohnehin keine)
        "ausgeschlossen_datum_nach_sitzung": sum(x["datum_nach_sitzung"] and x["ergebnis"] != "offen" for x in z),
        "gegenrechnung_titel_muster": _gegenrechnung_muster(z),
        "bootstrap_median_abstand": _bootstrap(klass),
        # Gabriel, 07.12.2026: Typmix zusaetzlich ausweisen, die Hauptzahl bleibt der gepoolte Abstand
        "bootstrap_je_gruppe": _bootstrap_je_gruppe(klass),
        "bootstrap_typmix_bereinigt": bootstrap_typmix(_zellen(klass), ziehungen=config.BOOTSTRAP_ZIEHUNGEN,
                                                       startwert=config.STARTWERT),
        # Pruefer 07.12.2026: die gewaehlte Gewichtung ist die fuer den Abstand guenstigste, die anderen daneben
        "bootstrap_typmix_andere_gewichte": {
            g: bootstrap_typmix(_zellen(klass), ziehungen=config.BOOTSTRAP_ZIEHUNGEN, startwert=config.STARTWERT, gewicht=g)
            for g in ("uebrige", "alle")},
        "anteil_mit_vertagung": round(sum(x["vertagungen"] > 0 for x in z) / n, 4) if n else None,
        "anteil_mit_vertagung_mobilitaet": round(sum(x["vertagungen"] > 0 for x in mob) / len(mob), 4) if mob else None,
        "ergebnisse": dict(Counter(x["ergebnis"] for x in z).most_common()),
        "mobilitaet": {"anzahl": len(mob), "anteil_an_klassifizierten": round(len(mob) / len(klass), 4) if klass else None,
                       "unterthemen": dict(Counter(x["unterthema"] for x in mob).most_common())},
        "volltext_kennzeichen": dict(Counter(x["_kennzeichen"] for x in lauf).most_common()),
        "anteil_ohne_volltext": round(sum(x["ohne_volltext"] == 1 for x in lauf) / len(lauf), 4) if lauf else None,
        "klassifiziert": len(klass),
        "klassifikation_fehler": sum(x["_fehler"] for x in z),
        "nicht_klassifiziert": sum(not x["_klassifiziert"] for x in z),
        "modell": {
            "name": config.MODELL,
            "aufrufe": len(lauf),
            "summe_sekunden": round(sum(x["_sek"] or 0 for x in lauf), 1),
            "mittel_sekunden": round(sum(x["_sek"] or 0 for x in lauf) / len(lauf), 2) if lauf else None,
            "summe_tokens_ein": sum(x["_tin"] or 0 for x in lauf),
            "summe_tokens_aus": sum(x["_tout"] or 0 for x in lauf),
            "mittel_tokens_ein": round(sum(x["_tin"] or 0 for x in lauf) / len(lauf)) if lauf else None,
            "summe_kosten_usd": round(sum(x["_kosten"] or 0 for x in lauf), 4),
            "mittel_kosten_usd": round(sum(x["_kosten"] or 0 for x in lauf) / len(lauf), 5) if lauf else None,
        },
    }


# Typen mit Fraktions- oder Bezirksnamen im Zusatz werden zusammengefasst; jeder andere, nicht bekannte Typ
# zaehlt als "sonstiger Typ" (Positivliste, damit kein kuenftiger Typname mit Namenszusatz in den Export geht).
OBERBEGRIFFE = ("mündliche Anfrage", "Anfrage/-n des Stadtbezirksbeirates", "Vorschlagsrecht SBR")
BEKANNTE_TYPEN = ("Petition", "Einwohneranfrage", "Infovorlage")


def ausgeschlossene_typen(con) -> dict:
    """Vorlagentypen im Zeitraum, die nicht zum Umfang gehoeren (db.im_umfang), mit Anzahl."""
    zaehler = Counter()
    for t, n in con.execute("select vorlagentyp, count(*) from vorlage where im_umfang = 0 and datum between ? and ? "
                            "group by vorlagentyp", (config.ZEITRAUM_VON, config.ZEITRAUM_BIS)):
        if not t:
            name = "ohne Typ"
        elif t in BEKANNTE_TYPEN:
            name = t
        else:
            name = next((o for o in OBERBEGRIFFE if t.startswith(o)), "sonstiger Typ")
        zaehler[name] += n
    return dict(sorted(zaehler.items(), key=lambda kv: (-kv[1], kv[0])))


def schreibe(con, ordner: Path, stand_datum: str) -> None:
    # Gabriel, 07.12.2026: Der Zeitraumfilter in zeilen() wuerde Vorlagen ohne Datum still verlieren.
    ohne_datum = con.execute("select count(*) from vorlage where im_umfang = 1 and trim(coalesce(datum, '')) = ''").fetchone()[0]
    if ohne_datum:
        raise ValueError(f"{ohne_datum} Vorlage(n) im Umfang ohne Datum, Export abgebrochen")
    ordner.mkdir(parents=True, exist_ok=True)
    z = zeilen(con)
    with open(ordner / "vorlagen.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=SPALTEN, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows({**x, "vorlagentyp": csv_typ(x["vorlagentyp"])} for x in z)
    k = kennzahlen(z, stand_datum)
    k["ausgeschlossene_vorlagentypen"] = ausgeschlossene_typen(con)
    # Gabriel, 08.12.2026: Intervall mit Klassifikationsfehler zusaetzlich, die Hauptzahl bleibt
    k["bootstrap_mit_fehlklassifikation"] = _fehlklassifikation(
        [x for x in z if x["_klassifiziert"] and not x["_fehler"]], ordner,
        {f for (f,) in con.execute("select distinct prompt_fassung from klasse")})
    (ordner / "kennzahlen.json").write_text(json.dumps(k, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    schreibe(db.verbinde(config.DB_PFAD), config.EXPORT, sys.argv[1])
