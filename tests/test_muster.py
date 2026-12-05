from ratsradar.muster import TITEL_MUSTER, ist_kandidat, normiere


def test_normiere_umlaute_und_umschrift():
    assert normiere("Straßenbahn ÄÖÜ") == normiere("strassenbahn aeoeue") == "strassenbahn aeoeue"


def test_kandidat_unabhaengig_von_schreibweise():
    assert ist_kandidat("Sanierung RADWEG Beispielstraße") and ist_kandidat("Strassenbahn Linie 7")


def test_kein_kandidat():
    assert not ist_kandidat("Wirtschaftsplan des Eigenbetriebs Kindertagesstätten")


def test_muster_sind_normiert():
    assert TITEL_MUSTER and all(m == normiere(m) for m in TITEL_MUSTER)
