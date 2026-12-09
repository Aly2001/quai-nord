"""Le réapprentissage automatique ne remplace jamais un réseau par un moins bon."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("reapprendre_reseau", Path(__file__).parent.parent / "outils" / "reapprendre_reseau.py")
rr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rr)


def test_premier_reseau_toujours_retenu():
    assert rr.garder_le_nouveau(0.20, None)


def test_meilleur_ou_presque_egal_retenu():
    assert rr.garder_le_nouveau(0.150, 0.160)
    assert rr.garder_le_nouveau(0.1615, 0.160)          # 0,9 % moins bon : le hasard de l'apprentissage


def test_moins_bon_refuse():
    assert not rr.garder_le_nouveau(0.170, 0.160)


def test_comparaison_sur_trois_journees_jamais_vues():
    import pandas as pd
    jours = list(pd.date_range("2026-11-01", "2026-11-10"))
    app, val, test = rr.decouper(jours)
    assert test == jours[-3:]                    # les 3 dernières : vues par aucun des deux réseaux
    assert val == jours[-4]                      # la validation (arrêt précoce) juste avant
    assert app == jours[:-4] and max(app) < val < min(test)


def test_pas_assez_de_journees():
    import pandas as pd
    import pytest
    with pytest.raises(SystemExit):
        rr.decouper(list(pd.date_range("2026-11-01", "2026-11-04")))
