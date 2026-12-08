import pytest

from ratsradar.kennzahlen import ERGEBNIS_KLASSE, je_vorlage

B1 = {"beginn": "2026-10-20T16:00:00+02:00", "gremium_id": "g1", "rolle": "beschließend", "ergebnis": "Vertagung"}
B2 = {"beginn": "2026-11-12T16:00:00+01:00", "gremium_id": "g2", "rolle": "beschließend", "ergebnis": "Zustimmung"}


def test_durchlaufzeit_bis_letztem_ergebnis():
    assert je_vorlage("2026-10-01", [B1, B2]) == {"durchlaufzeit_tage": 42, "anzahl_gremien": 2, "vertagungen": 1,
                                                  "ergebnis": "beschlossen", "datum_nach_sitzung": False}


def test_vorlagendatum_nach_einer_sitzung_gibt_keine_durchlaufzeit():
    # Gabriel, 06.12.2026: Liegt irgendeine Sitzung vor dem Vorlagendatum, ist das Datum unplausibel.
    k = je_vorlage("2026-11-01", [B1, B2])
    assert k["durchlaufzeit_tage"] is None and k["datum_nach_sitzung"] is True
    assert k["ergebnis"] == "beschlossen" and k["vertagungen"] == 1


def test_sitzung_am_vorlagentag_ist_plausibel():
    k = je_vorlage("2026-11-12", [B2])
    assert k["durchlaufzeit_tage"] == 0 and k["datum_nach_sitzung"] is False


def test_nur_vertagt_ist_offen():
    k = je_vorlage("2026-10-01", [B1])
    assert (k["durchlaufzeit_tage"], k["ergebnis"], k["vertagungen"]) == (None, "offen", 1)


@pytest.mark.parametrize("datum", [None, "", "  "])
def test_fehlendes_datum_macht_entscheidung_nicht_offen(datum):
    # Gabriel, 07.12.2026 (Schutztest): ohne Vorlagendatum keine Durchlaufzeit, das Ergebnis bleibt sichtbar.
    k = je_vorlage(datum, [B1, B2])
    assert (k["durchlaufzeit_tage"], k["ergebnis"], k["vertagungen"]) == (None, "beschlossen", 1)
    assert k["datum_nach_sitzung"] is False


def _b(beginn, ergebnis, gremium="g1"):
    return {"beginn": beginn, "gremium_id": gremium, "rolle": "beschließend", "ergebnis": ergebnis}


@pytest.mark.parametrize("ergebnisse", [("Zustimmung", "Ablehnung"), ("Ablehnung", "Zustimmung"),
                                        ("Zustimmung", "zur Kenntnis genommen"), ("Ablehnung", "Verweisung")])
def test_gleichstand_verschiedener_klassen_ist_sonstig(ergebnisse):
    # Gabriel, 08.12.2026 (Schutztest): gleicher Beginn, verschiedene Klassen = Richtung unklar, nicht Klassenname
    t = "2026-11-12T16:00:00+01:00"
    k = je_vorlage("2026-10-01", [B1] + [_b(t, e, f"g{i}") for i, e in enumerate(ergebnisse)])
    assert (k["ergebnis"], k["durchlaufzeit_tage"]) == ("sonstig", 42)


def test_gleichstand_gleicher_klasse_bleibt_die_klasse():
    t = "2026-11-12T16:00:00+01:00"
    k = je_vorlage("2026-10-01", [_b(t, "Zustimmung"), _b(t, "Zustimmung mit Änderung", "g2")])
    assert k["ergebnis"] == "beschlossen"


def test_frueherer_anderer_ausgang_ist_kein_gleichstand():
    k = je_vorlage("2026-10-01", [_b("2026-11-01T16:00:00+01:00", "Ablehnung"), B2])
    assert k["ergebnis"] == "beschlossen"


def test_ohne_beratung_ist_offen():
    assert je_vorlage("2026-10-01", []) == {"durchlaufzeit_tage": None, "anzahl_gremien": 0, "vertagungen": 0,
                                            "ergebnis": "offen", "datum_nach_sitzung": False}


def test_unbekanntes_ergebnis_bleibt_sichtbar():
    assert je_vorlage("2026-10-01", [{**B2, "ergebnis": "Kenntnisnahme mit Auflage"}])["ergebnis"] == "unbekannt"


def test_reihenfolge_der_eingabe_ist_egal():
    assert je_vorlage("2026-10-01", [B2, B1]) == je_vorlage("2026-10-01", [B1, B2])


def test_leeres_ergebnis_und_fehlender_beginn_stuerzen_nicht_ab():
    k = je_vorlage("2026-10-01", [{**B2, "ergebnis": None}, {**B2, "beginn": None, "gremium_id": "g3"}])
    assert k["ergebnis"] == "offen" and k["durchlaufzeit_tage"] is None and k["anzahl_gremien"] == 2


def test_klassen_der_haeufigsten_werte():
    assert ERGEBNIS_KLASSE["Zustimmung mit Änderung"] == "beschlossen"
    assert ERGEBNIS_KLASSE["Ablehnung"] == "abgelehnt"
    assert ERGEBNIS_KLASSE["Vertagung nach 22 Uhr"] == "vertagt"
    assert ERGEBNIS_KLASSE["zur Kenntnis genommen"] == "sonstig"
    assert set(ERGEBNIS_KLASSE.values()) == {"beschlossen", "abgelehnt", "vertagt", "sonstig"}
