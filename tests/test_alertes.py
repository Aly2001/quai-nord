"""Les alertes : quoi envoyer, une seule fois, et jamais la nuit."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

import alertes as al

PARIS = ZoneInfo("Europe/Paris")
TRAIN = {"de": "Boulogne - Tintelleries", "a": "Calais Ville", "heure": "07:13", "arrivee": "07:39", "repetition": "une",
         "jour": "2026-10-28", "rappel": {"minute": 422, "texte": "À pied, 6 min"}, "url": "/partir?id=x"}
HORAIRE = {"heure": "07:13", "trip_id": "T1", "stop_id": "BT", "suite": [{"gare": "Calais Ville", "heure": "07:39", "stop_id": "CV"}]}
JOUR = date(2026, 10, 28)
a = lambda hh, mm, j=28: datetime(2026, 10, j, hh, mm, tzinfo=PARIS)
direct = lambda statut="PREVU", retard=0: {"trajets": {"T1": {"statut": statut, "arrets": {"BT": [None, retard * 60, False]}}}}


def test_les_jours_a_verifier():
    assert al.jours_a_verifier(TRAIN, a(20, 0, 27)) == [JOUR]                  # la veille : pour une suppression annoncée
    semaine = dict(TRAIN, repetition="semaine", jour=None)
    assert al.jours_a_verifier(semaine, datetime(2026, 10, 30, 20, 0, tzinfo=PARIS)) == [date(2026, 10, 30)]   # vendredi : pas samedi


def test_retrouver_le_train():
    assert al.retrouver_train([HORAIRE], "07:13", "Calais Ville") is HORAIRE
    assert al.retrouver_train([HORAIRE], "07:13", "Lille Flandres") is None


def test_supprime_une_seule_fois_et_avec_le_suivant():
    ev, etat = al.decider(TRAIN, JOUR, HORAIRE, direct("SUPPRIME"), {}, a(6, 30), suivant="07:43")
    assert [e[0] for e in ev] == ["supprime"]
    titre, corps = al.composer(*ev[0], "fr")
    assert titre == "🔴 Votre train de 07:13 est supprimé" and "07:43" in corps
    assert al.decider(TRAIN, JOUR, HORAIRE, direct("SUPPRIME"), etat, a(6, 35))[0] == []      # déjà envoyé


def test_retard_aggravation_et_retour_a_l_heure():
    ev, etat = al.decider(TRAIN, JOUR, HORAIRE, direct(retard=8), {}, a(6, 30))
    assert ev[0][0] == "retard" and "partez comme prévu" in al.composer(*ev[0], "fr")[1]
    assert al.decider(TRAIN, JOUR, HORAIRE, direct(retard=12), etat, a(6, 35))[0] == []        # +4 min : on ne redit rien
    ev2, etat = al.decider(TRAIN, JOUR, HORAIRE, direct(retard=20), etat, a(6, 40))
    assert ev2[0][0] == "retard"                                                                # +12 min : nouvelle alerte
    ev3, etat = al.decider(TRAIN, JOUR, HORAIRE, direct(retard=0), etat, a(6, 45))
    assert ev3 == []                                     # de nouveau à l'heure : rien n'est envoyé (l'essentiel seulement)
    ev4, _ = al.decider(TRAIN, JOUR, HORAIRE, direct(retard=7), etat, a(6, 48))
    assert ev4[0][0] == "retard"                         # mais un nouveau retard est de nouveau signalé


def test_le_rappel_dix_minutes_avant_de_partir():
    assert al.decider(TRAIN, JOUR, HORAIRE, direct(), {}, a(6, 40))[0] == []                   # 22 min avant : trop tôt
    ev, etat = al.decider(TRAIN, JOUR, HORAIRE, direct(), {}, a(6, 55))                        # 7 min avant 07:02
    assert ev[0][0] == "rappel"
    titre, corps = al.composer(*ev[0], "en")
    assert titre == "🏠 Leave in 7 min"                                         # court : il tient sur l'écran verrouillé
    assert "Your 07:13 train, Boulogne - Tintelleries → Calais Ville" in corps and "On time" in corps
    assert al.decider(TRAIN, JOUR, HORAIRE, direct(), etat, a(6, 57))[0] == []                 # une seule fois


def test_rien_apres_le_depart_et_rien_la_nuit():
    assert al.decider(TRAIN, JOUR, HORAIRE, direct(retard=9), {}, a(7, 30))[0] == []
    assert al.la_nuit(a(23, 30)) and al.la_nuit(a(5, 59)) and not al.la_nuit(a(6, 0))



def test_un_train_disparu_des_horaires_une_alerte_et_pas_de_rappel():
    # Le 06:24 n'est plus dans les horaires du jour : à l'heure du rappel, on prévient qu'il ne circule pas
    ev, etat = al.decider(TRAIN, JOUR, None, direct(), {}, a(6, 55), proche="07:27")
    assert [e[0] for e in ev] == ["disparu"]                                  # et surtout pas « rappel »
    titre, corps = al.composer(*ev[0], "fr")
    assert titre == "⚠️ Votre train de 07:13 ne circule pas aujourd'hui" and "07:27" in corps
    assert al.decider(TRAIN, JOUR, None, direct(), etat, a(6, 58), proche="07:27")[0] == []    # une seule fois
    # Sans fichier d'horaires pour ce jour, on ne conclut rien
    assert al.decider(TRAIN, JOUR, None, direct(), {}, a(6, 55), departs_charges=False)[0] == []


def test_le_train_le_plus_proche():
    departs = [dict(HORAIRE, heure=h) for h in ("05:49", "07:13", "07:27")]
    assert al.train_le_plus_proche(departs, "06:24", "Calais Ville") == "07:13"


# ---------- Les rappels des bus favoris, sur les VRAIES données de Calais ----------
import json as _json
from datetime import timedelta as _td

_RESEAU = _json.loads((al.BUS / "calais.json").read_text(encoding="utf-8"))
_HORAIRES = _json.loads((al.BUS / "calais_horaires.json").read_text(encoding="utf-8"))
_LIGNE4 = next(k for k, l in _RESEAU["lignes"].items() if l["nom"] == "4")
_UFR = [i for i, a in _RESEAU["arrets"].items() if a[0] == "UFR"]
RAPPEL = {"code": "calais", "ligneId": _LIGNE4, "ligne": "4", "direction": "C.cial la Francaise", "arret": "UFR",
          "ids": _UFR, "heure": 615, "jours": [0, 1, 2, 3, 4], "avance": 5}
JEUDI = date(2026, 11, 5)


def test_les_passages_du_bus_comme_le_site():
    heures = al.passages_du_bus(_RESEAU, _HORAIRES, RAPPEL, JEUDI)
    assert al.en_heure(al.bus_le_plus_proche(heures, 615)) == "10:19"          # la 4 à UFR, un jeudi (vu dans la maquette)
    assert heures == sorted(heures) and len(heures) > 20


def test_l_arret_est_retrouve_par_son_nom_si_les_identifiants_changent():
    sans_ids = dict(RAPPEL, ids=["N_EXISTE_PLUS"])
    assert al.passages_du_bus(_RESEAU, _HORAIRES, sans_ids, JEUDI) == al.passages_du_bus(_RESEAU, _HORAIRES, RAPPEL, JEUDI)


def test_le_rappel_du_bus_part_une_fois_au_bon_moment():
    bus = 10 * 60 + 19
    assert al.decider_bus(RAPPEL, bus, {}, a(10, 10, 5).replace(month=11))[0] is None        # trop tôt (9 min avant)
    valeurs, etat = al.decider_bus(RAPPEL, bus, {}, a(10, 14, 5).replace(month=11))
    assert valeurs["dans"] == 5
    titre, corps = al.composer("bus", valeurs, "fr")
    assert titre == "🚌 Bus 4 à UFR dans 5 min" and "10:19" in corps and "prévus" in corps
    assert al.decider_bus(RAPPEL, bus, etat, a(10, 16, 5).replace(month=11))[0] is None      # déjà envoyé
    assert al.decider_bus(RAPPEL, bus, {}, a(10, 19, 5).replace(month=11))[0] is None        # le bus passe : trop tard


def test_le_rappel_du_bus_respecte_les_jours():
    samedi = datetime(2026, 11, 7, 10, 14, tzinfo=PARIS)
    assert al.decider_bus(RAPPEL, 619, {}, samedi)[0] is None
    assert al.decider_bus(dict(RAPPEL, jours=[5]), 619, {}, samedi)[0] is not None


def test_une_notification_passee_s_efface_toute_seule():
    jeudi = date(2026, 11, 5)
    bus = datetime.fromtimestamp(al.expiration(jeudi, 10 * 60 + 20) / 1000, PARIS)
    assert (bus.hour, bus.minute) == (10, 20)                                  # le bus de 10:19, + 1 min
    retard = al.fin_de_validite("retard", TRAIN, {"minutes": 8}, JOUR)
    assert datetime.fromtimestamp(retard / 1000, PARIS).strftime("%H:%M") == "07:23"   # départ annoncé 07:21, + 2 min
    rappel = al.fin_de_validite("rappel", TRAIN, {}, JOUR)
    assert datetime.fromtimestamp(rappel / 1000, PARIS).strftime("%H:%M") == "07:14"


def test_le_rappel_vaut_pour_CE_bus_et_dit_s_il_ne_passe_plus():
    heures = al.passages_du_bus(_RESEAU, _HORAIRES, RAPPEL, JEUDI)
    assert al.le_bus_du_rappel(heures, 619) == 619                             # le bus de 10:19
    assert al.le_bus_du_rappel([600, 700], 619) is None                         # plus aucun bus à moins de 10 min
    valeurs, _ = al.decider_bus(dict(RAPPEL, heure=619), 619, {}, a(10, 14, 5).replace(month=11))
    titre, corps = al.composer("bus_absent", {**valeurs, "prevu": "10:19", "proche": "10:40"}, "fr")
    assert titre == "⚠️ Le bus 4 de 10:19 ne passe pas aujourd'hui" and "10:40" in corps


def test_un_rappel_une_fois_ne_vaut_que_ce_jour_la():
    une = dict(RAPPEL, jours=[3], jour="2026-11-05")
    assert al.decider_bus(une, 619, {}, a(10, 14, 5).replace(month=11))[0] is not None
    assert al.decider_bus(une, 619, {}, datetime(2026, 11, 12, 10, 14, tzinfo=PARIS))[0] is None    # jeudi suivant


def test_un_trajet_avec_correspondance_est_retrouve():
    # 10/12 : Calais 11:29 -> Dunkerque, via Hazebrouck. La K71 de 11:29 s'arrête à Hazebrouck :
    # sans la correspondance, on la croyait disparue (fausse alerte « ne circule pas »).
    k71 = {"heure": "11:29", "trip_id": "K71", "stop_id": "CV",
           "suite": [{"gare": "Saint-Omer", "heure": "11:58", "stop_id": "SO"},
                     {"gare": "Hazebrouck", "heure": "12:12", "stop_id": "HZ"}]}
    assert al.retrouver_train([k71], "11:29", "Dunkerque") is None                     # l'ancien comportement
    assert al.retrouver_train([k71], "11:29", "Dunkerque", "Hazebrouck") is k71
    suivi = {"de": "Calais Ville", "a": "Dunkerque", "heure": "11:29", "arrivee": "13:37", "repetition": "une",
             "jour": "2026-12-10", "correspondance": "Hazebrouck", "url": "/partir?id=x"}
    horaire = al.retrouver_train([k71], suivi["heure"], suivi["a"], suivi["correspondance"])
    evenements, _ = al.decider(suivi, date(2026, 12, 10), horaire, None, {}, datetime(2026, 12, 10, 10, 50, tzinfo=PARIS))
    assert not any(type_ == "disparu" for type_, _ in evenements)
