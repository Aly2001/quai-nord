"""
Les ALERTES des trains suivis, envoyées toutes les 5 minutes (planifiées sur la VM, avec cron).

  1. On relit les abonnements (un fichier par téléphone, dans le stockage Google Cloud, écrit par le serveur de Nora).
  2. Pour chaque train suivi qui circule aujourd'hui (ou demain, pour une suppression déjà annoncée),
     on le retrouve dans les horaires du jour (site/public/horaires) et dans le direct de la SNCF.
  3. On décide quoi envoyer, UNE SEULE FOIS par événement (l'état est gardé dans alertes_etat.json) :
       - supprimé        : avec le train suivant ;
       - retard (≥ 5 min) : pour information, en conseillant de partir comme prévu (un retard peut se réduire) ;
                            une nouvelle alerte seulement s'il s'aggrave de 10 min ou plus ;
       - le rappel        : « Partez dans 10 min », 10 minutes avant l'heure de départ de chez soi.
  4. La nuit (23 h - 6 h), rien ne part : ce qui reste vrai au matin part à 6 h.
  5. Les RAPPELS DES BUS FAVORIS : les jours choisis, « Bus 4 à UFR dans 5 min », pour le bus le plus proche de
     l'heure choisie, retrouvé dans les horaires prévus du réseau (site/public/bus), une seule fois par jour.

Les clés : la clé privée VAPID (secrets/vapid_private.pem) ne quitte jamais la VM et n'est pas dans Git.
    python alertes.py            (une vérification, comme le fera cron)
    python alertes.py --essai    (n'envoie rien : affiche seulement ce qui partirait)
"""
import json
import sys
import time
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests                    # déjà utilisé par le collecteur sur la VM

RACINE = Path(__file__).resolve().parent
HORAIRES = RACINE / "site" / "public" / "horaires"
BUS = RACINE / "site" / "public" / "bus"
FICHIER_ETAT = RACINE / "alertes_etat.json"
CLE_PRIVEE = RACINE / "secrets" / "vapid_private.pem"
SEAU = "quai-nord-transfert-aly"
DIRECT = "https://quai-nord.web.app/api/temps-reel"
SITE = "https://quai-nord.web.app"
PARIS = ZoneInfo("Europe/Paris")

RETARD_MIN = 5            # minutes : à partir de là, on prévient
AGGRAVATION = 10          # minutes de plus pour une nouvelle alerte de retard
RAPPEL_AVANT = 10         # minutes avant le départ de chez soi
NUIT = (23, 6)            # de 23 h à 6 h, aucune notification

TEXTES = {
    "fr": {
        "supprime": ("🔴 Votre train de {heure} est supprimé", "{de} → {a}. Prochain train : {suivant}.",
                     "{de} → {a}. Touchez pour voir les autres trains."),
        "retard": ("🟠 Votre train de {heure} a {minutes} min de retard",
                   "{de} → {a}. Départ annoncé à {nouvelle}. Par prudence, partez comme prévu : un retard peut se réduire."),
        "heure": ("🟢 Votre train de {heure} est de nouveau à l'heure", "{de} → {a}, d'après la SNCF."),
        "disparu": ("⚠️ Votre train de {heure} ne circule pas {quand}", "{de} → {a}. La SNCF a modifié ses horaires. Le plus proche : {proche}.",
                    "{de} → {a}. La SNCF a modifié ses horaires. Touchez pour voir les autres trains."),
        "aujourdhui": "aujourd'hui", "demain": "demain",
        "rappel": ("🏠 Partez dans {dans} min", "Votre train de {heure}, {de} → {a}. {texte}. {etat}"),
        "etat_heure": "À l'heure pour l'instant.",
        "etat_retard": "Retard annoncé : {minutes} min, mais partez comme prévu.",
        "etat_inconnu": "",
        "bus": ("🚌 Bus {ligne} à {arret} dans {dans} min", "{heure} vers {direction}. Horaires prévus."),
        "bus_absent": ("⚠️ Le bus {ligne} de {prevu} ne passe pas aujourd'hui", "{arret}. Le réseau a modifié ses horaires. Le plus proche : {proche}.",
                       "{arret}. Le réseau a modifié ses horaires. Touchez pour voir les autres bus."),
    },
    "en": {
        "supprime": ("🔴 Your {heure} train is cancelled", "{de} → {a}. Next train: {suivant}.",
                     "{de} → {a}. Tap to see other trains."),
        "retard": ("🟠 Your {heure} train is {minutes} min late",
                   "{de} → {a}. Expected to leave at {nouvelle}. To be safe, leave as planned: a delay can shrink."),
        "heure": ("🟢 Your {heure} train is on time again", "{de} → {a}, according to SNCF."),
        "disparu": ("⚠️ Your {heure} train isn't running {quand}", "{de} → {a}. SNCF has changed its timetable. Nearest train: {proche}.",
                    "{de} → {a}. SNCF has changed its timetable. Tap to see other trains."),
        "aujourdhui": "today", "demain": "tomorrow",
        "rappel": ("🏠 Leave in {dans} min", "Your {heure} train, {de} → {a}. {texte}. {etat}"),
        "etat_heure": "On time for now.",
        "etat_retard": "{minutes} min delay announced, but leave as planned.",
        "etat_inconnu": "",
        "bus": ("🚌 Bus {ligne} at {arret} in {dans} min", "{heure} towards {direction}. Scheduled times."),
        "bus_absent": ("⚠️ The {prevu} line {ligne} bus isn't running today", "{arret}. The network has changed its timetable. Nearest: {proche}.",
                       "{arret}. The network has changed its timetable. Tap to see other buses."),
    },
}


# ---------- Les petits outils ----------
def normaliser(texte):
    sans = unicodedata.normalize("NFD", texte or "")
    sans = "".join(c for c in sans if unicodedata.category(c) != "Mn").lower()
    return " ".join("".join(c if c.isalnum() else " " for c in sans).split())


def en_minutes(hhmm):
    h, m = map(int, hhmm.split(":"))
    return h * 60 + m


def en_heure(minutes):
    minutes %= 1440
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def jours_a_verifier(train, maintenant):
    """Les jours où ce train suivi peut faire l'objet d'une alerte : aujourd'hui, et demain (suppressions annoncées)."""
    aujourdhui = maintenant.date()
    candidats = [aujourdhui, aujourdhui + timedelta(days=1)]
    if train["repetition"] == "une":
        return [j for j in candidats if j.isoformat() == train.get("jour")]
    return [j for j in candidats if j.weekday() < 5]


def retrouver_train(departs, heure, arrivee_gare, correspondance=None):
    """Le train qui part à « heure » et passe ensuite par la gare d'arrivée (comme le site).
    Avec correspondance, le 1er train ne va que jusqu'à la gare où l'on change : c'est elle qu'on cherche."""
    cible = normaliser(correspondance or arrivee_gare)
    for train in departs:
        if train["heure"] == heure and any(cible in normaliser(s["gare"]) for s in train.get("suite", [])):
            return train
    return None


def train_suivant(departs, train, arrivee_gare):
    cible = normaliser(arrivee_gare)
    for autre in departs:
        if autre["heure"] > train["heure"] and any(cible in normaliser(s["gare"]) for s in autre.get("suite", [])):
            return autre["heure"]
    return None


def train_le_plus_proche(departs, heure, arrivee_gare):
    """Pour un train disparu : le PREMIER train vers la même gare à partir de son heure (on ne propose pas un train
    plus tôt, qu'on aurait déjà raté) ; s'il n'y en a plus, le dernier avant."""
    cible = normaliser(arrivee_gare)
    candidats = sorted(t["heure"] for t in departs if any(cible in normaliser(s["gare"]) for s in t.get("suite", [])))
    apres = [h for h in candidats if h >= heure]
    return apres[0] if apres else (candidats[-1] if candidats else None)


def etat_du_direct(direct, train):
    """{ "supprime": bool, "retard": minutes } d'après le direct de la SNCF (None si le train n'y est pas)."""
    info = (direct or {}).get("trajets", {}).get(train.get("trip_id"))
    if not info:
        return None
    if info.get("statut") == "SUPPRIME":
        return {"supprime": True, "retard": 0}
    arret = info.get("arrets", {}).get(train.get("stop_id"), [None, None, False])
    secondes = arret[1] if arret[1] is not None else (arret[0] or 0)
    return {"supprime": False, "retard": round(secondes / 60)}


# ---------- La décision : quoi envoyer, une seule fois ----------
def decider(train, jour, train_horaire, direct, deja, maintenant, suivant=None, proche=None, departs_charges=True):
    """Renvoie (événements à envoyer, nouvel état). deja : ce qui a déjà été envoyé pour ce train ce jour-là.
    Un événement : (type, valeurs) ; types : supprime, retard, heure, rappel."""
    etat = dict(deja)
    evenements = []
    aujourdhui = jour == maintenant.date()
    minutes = maintenant.hour * 60 + maintenant.minute
    depart = en_minutes(train["heure"])
    if aujourdhui and minutes > depart + 5:                       # le train est parti : plus rien à dire
        return evenements, etat
    valeurs = {"heure": train["heure"], "de": train["de"], "a": train["a"]}
    if train_horaire is None:
        # Le train n'est plus dans les horaires de ce jour (la SNCF a changé son plan) : on prévient une fois,
        # et on n'envoie surtout pas de rappel « Partez » pour un train qui ne viendra pas.
        if departs_charges and not etat.get("disparu"):
            evenements.append(("disparu", {**valeurs, "proche": proche, "jour": "aujourdhui" if aujourdhui else "demain"}))
            etat["disparu"] = True
        return evenements, etat
    info = etat_du_direct(direct, train_horaire)
    if info and info["supprime"]:
        if not etat.get("supprime"):
            evenements.append(("supprime", {**valeurs, "suivant": suivant}))
            etat["supprime"] = True
        return evenements, etat                                    # supprimé : ni retard, ni rappel
    if aujourdhui and info:
        retard = info["retard"]
        deja_retard = etat.get("retard", 0)
        if retard >= RETARD_MIN and (deja_retard == 0 or retard >= deja_retard + AGGRAVATION):
            evenements.append(("retard", {**valeurs, "minutes": retard, "nouvelle": en_heure(depart + retard)}))
            etat["retard"] = retard
        elif retard < 2 and deja_retard > 0:
            etat["retard"] = 0              # de nouveau à l'heure : pas de notification (l'essentiel seulement),
                                            # mais un nouveau retard pourra de nouveau être signalé
    rappel = train.get("rappel")
    if aujourdhui and rappel and not etat.get("rappel"):
        dans = rappel["minute"] - minutes
        if 0 <= dans <= RAPPEL_AVANT:
            retard = info["retard"] if info else None
            evenements.append(("rappel", {**valeurs, "dans": dans, "texte": rappel["texte"], "retard": retard}))
            etat["rappel"] = True
    return evenements, etat


def composer(type_, valeurs, langue):
    """Le titre et le texte de la notification, dans la langue du téléphone."""
    t = TEXTES.get(langue, TEXTES["fr"])
    if type_ == "supprime":
        titre, avec, sans = t["supprime"]
        return titre.format(**valeurs), (avec if valeurs.get("suivant") else sans).format(**valeurs)
    if type_ == "disparu":
        titre, avec, sans = t["disparu"]
        valeurs = {**valeurs, "quand": t[valeurs["jour"]]}
        return titre.format(**valeurs), (avec if valeurs.get("proche") else sans).format(**valeurs)
    if type_ == "bus_absent":
        titre, avec, sans = t["bus_absent"]
        return titre.format(**valeurs), (avec if valeurs.get("proche") else sans).format(**valeurs)
    if type_ == "rappel":
        retard = valeurs.get("retard")
        etat = t["etat_retard"].format(minutes=retard) if retard and retard >= RETARD_MIN else t["etat_heure"] if retard is not None else t["etat_inconnu"]
        titre, corps = t["rappel"]
        return titre.format(**valeurs), corps.format(**valeurs, etat=etat).strip()
    titre, corps = t[type_]
    return titre.format(**valeurs), corps.format(**valeurs)


# ---------- Les rappels des bus favoris (le même calcul que le site, voir trajetBus.js) ----------
def charger_reseau(cache, code):
    """Le réseau de bus et ses horaires prévus (site/public/bus), lus une seule fois par passage."""
    if code not in cache:
        try:
            cache[code] = (json.loads((BUS / f"{code}.json").read_text(encoding="utf-8")),
                           json.loads((BUS / f"{code}_horaires.json").read_text(encoding="utf-8")))
        except (OSError, ValueError):
            cache[code] = (None, None)
    return cache[code]


def calendriers_du_jour(horaires, jour):
    """Les calendriers qui circulent ce jour-là (comme calendriersDuJour dans le site)."""
    rang = (jour - datetime.strptime(horaires["debut"], "%Y-%m-%d").date()).days
    return {str(n) for n, motif in enumerate(horaires["jours"]) if 0 <= rang < len(motif) and motif[rang] == "1"}


def passages_du_bus(reseau, horaires, rappel, jour):
    """Les heures de passage (minutes du jour) de la ligne, dans la direction, à l'arrêt du rappel ce jour-là.
    L'arrêt est retrouvé par ses identifiants, ou par son nom si les identifiants ont changé."""
    ids = {i for i in rappel["ids"] if i in reseau["arrets"]}
    if not ids:
        ids = {i for i, a in reseau["arrets"].items() if normaliser(a[0]) == normaliser(rappel["arret"])}
    aujourdhui = calendriers_du_jour(horaires, jour)
    hier = calendriers_du_jour(horaires, jour - timedelta(days=1))
    direction = normaliser(rappel["direction"])
    heures = set()
    for k, p in enumerate(reseau["parcours"]):
        if p["ligne"] != rappel["ligneId"] or normaliser(p["direction"]) != direction:
            continue
        for i, arret in enumerate(p["arrets"][:-1]):              # au terminus, le bus ne repart pas
            if arret not in ids:
                continue
            decalage = p["minutes"][i] if p.get("minutes") else i * 2
            for calendrier, departs in (horaires["departs"][k] or {}).items():
                for actifs, veille in ((aujourdhui, 0), (hier, -1440)):
                    if calendrier in actifs:
                        heures.update(d + decalage + veille for d in departs if 0 <= d + decalage + veille < 1440)
    return sorted(heures)


TOLERANCE_BUS = 10        # minutes : au-delà, ce n'est plus « le bus de 19:27 » (le réseau a changé ses horaires)


def bus_le_plus_proche(heures, visee):
    return min(heures, key=lambda h: (abs(h - visee), h)) if heures else None


def le_bus_du_rappel(heures, visee):
    """CE bus : celui qui passe à l'heure choisie (à quelques minutes près si le réseau l'a décalé), sinon None."""
    proche = bus_le_plus_proche(heures, visee)
    return proche if proche is not None and abs(proche - visee) <= TOLERANCE_BUS else None


def decider_bus(rappel, minute_bus, deja, maintenant):
    """Le rappel part une fois, entre « avance » minutes avant le bus et son passage. Renvoie (valeurs ou None, état)."""
    if minute_bus is None or deja.get("envoye") or maintenant.weekday() not in rappel["jours"]:
        return None, dict(deja)
    if rappel.get("jour") and rappel["jour"] != maintenant.date().isoformat():       # « une fois » : ce jour-là seulement
        return None, dict(deja)
    minutes = maintenant.hour * 60 + maintenant.minute
    dans = minute_bus - minutes
    if not 0 < dans <= rappel["avance"]:
        return None, dict(deja)
    valeurs = {"ligne": rappel["ligne"], "arret": rappel["arret"], "dans": dans, "heure": en_heure(minute_bus),
               "direction": rappel["direction"]}
    return valeurs, {**deja, "envoye": True}


def expiration(jour, minute):
    """Le moment (en millisecondes) où une notification n'a plus de sens : le téléphone l'efface ensuite tout seul."""
    debut = datetime(jour.year, jour.month, jour.day, tzinfo=PARIS)
    return int((debut + timedelta(minutes=minute)).timestamp() * 1000)


def fin_de_validite(type_, train, valeurs, jour):
    """Rappel : jusqu'au départ du train ; retard : jusqu'au départ annoncé ; suppression : 30 min après l'heure prévue."""
    depart = en_minutes(train["heure"])
    if type_ == "retard":
        return expiration(jour, depart + valeurs.get("minutes", 0) + 2)
    if type_ == "rappel":
        return expiration(jour, depart + 1)
    return expiration(jour, depart + 30)


def la_nuit(maintenant):
    return maintenant.hour >= NUIT[0] or maintenant.hour < NUIT[1]


# ---------- Les fichiers ----------
def lire_departs(cache, index, nom_gare, jour):
    cle = (nom_gare, jour)
    if cle not in cache:
        gare = next((g for g in index["gares"] if normaliser(g["nom"]) == normaliser(nom_gare)), None)
        chemin = HORAIRES / gare["slug"] / f"{jour}.json" if gare else None
        cache[cle] = json.loads(chemin.read_text(encoding="utf-8"))["departs"] if chemin and chemin.exists() else []
    return cache[cle]


def lire_etat():
    try:
        return json.loads(FICHIER_ETAT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def main(arguments=None):
    arguments = sys.argv[1:] if arguments is None else arguments
    essai = "--essai" in arguments
    maintenant = datetime.now(PARIS)
    from google.cloud import storage
    seau = storage.Client().bucket(SEAU)
    abonnements = [(b, json.loads(b.download_as_text())) for b in seau.list_blobs(prefix="alertes/")]
    if not abonnements:
        print("Aucun abonnement.")
        return 0
    index = json.loads((HORAIRES / "gares.json").read_text(encoding="utf-8"))
    try:
        direct = requests.get(DIRECT, timeout=20).json()
    except Exception as erreur:                                      # sans direct : seulement les rappels
        print(f"Direct indisponible : {erreur}")
        direct = None
    etat, cache, envoyes, reseaux = lire_etat(), {}, 0, {}
    for blob, abonnement in abonnements:
        for rappel in abonnement.get("bus", []):
            reseau, horaires_bus = charger_reseau(reseaux, rappel["code"])
            if not reseau:
                continue
            jour = maintenant.date()
            heures = passages_du_bus(reseau, horaires_bus, rappel, jour)
            minute_bus = le_bus_du_rappel(heures, rappel["heure"])
            cle = f"{blob.name}|{jour}|bus|{rappel['code']}|{rappel['ligneId']}|{rappel['direction']}|{rappel['arret']}|{rappel['heure']}"
            type_ = "bus"
            if not heures:
                continue                  # la ligne ne passe pas du tout ce jour-là (un dimanche) : rien à dire
            if minute_bus is None:
                # CE bus ne passe pas aujourd'hui (le réseau a changé ses horaires) : on le dit, au moment du rappel, une fois
                valeurs, nouvel = decider_bus(rappel, rappel["heure"], etat.get(cle, {}), maintenant)
                if valeurs:
                    apres = [h for h in heures if h >= rappel["heure"]]
                    valeurs = {**valeurs, "prevu": en_heure(rappel["heure"]), "proche": en_heure(apres[0]) if apres else None}
                type_ = "bus_absent"
                minute_bus = rappel["heure"]
            else:
                valeurs, nouvel = decider_bus(rappel, minute_bus, etat.get(cle, {}), maintenant)
            if not valeurs or la_nuit(maintenant):
                continue
            titre, corps = composer(type_, valeurs, abonnement.get("langue", "fr"))
            print(f"   {type_:8} {valeurs['heure']} {rappel['ligne']} {rappel['arret']} : {titre}")
            if essai:
                continue
            if envoyer(abonnement["abonnement"], titre, corps, SITE + "/bus", blob,
                       expire=expiration(jour, minute_bus + 1), tag=f"bus|{rappel['ligneId']}|{rappel['arret']}"):
                envoyes += 1
                etat[cle] = {**nouvel, "le": jour.isoformat()}      # noté seulement si l'envoi a réussi
        for train in abonnement.get("trains", []):
            for jour in jours_a_verifier(train, maintenant):
                departs = lire_departs(cache, index, train["de"], jour.isoformat())
                horaire = retrouver_train(departs, train["heure"], train["a"], train.get("correspondance"))
                cle = f"{blob.name}|{jour}|{train['de']}|{train['heure']}"
                suivant = train_suivant(departs, horaire, train["a"]) if horaire else None
                proche = None if horaire else train_le_plus_proche(departs, train["heure"], train["a"])
                # Sans fichier d'horaires pour ce jour (pas encore exporté), on ne conclut pas que le train a disparu
                evenements, nouvel = decider(train, jour, horaire, direct, etat.get(cle, {}), maintenant, suivant,
                                             proche, departs_charges=bool(departs))
                if not evenements:
                    continue
                if la_nuit(maintenant):
                    continue                                       # rien la nuit ; l'état ne change pas
                tout_envoye = True
                for type_, valeurs in evenements:
                    titre, corps = composer(type_, valeurs, abonnement.get("langue", "fr"))
                    print(f"   {type_:8} {train['heure']} {train['de']} -> {train['a']} : {titre}")
                    if essai:
                        continue
                    if not envoyer(abonnement["abonnement"], titre, corps, SITE + train.get("url", "/"), blob,
                                   expire=fin_de_validite(type_, train, valeurs, jour)):
                        tout_envoye = False
                        break
                    envoyes += 1
                # On ne note « envoyé » que si l'envoi a réussi : sinon, on réessaiera dans 5 minutes
                if not essai and tout_envoye:
                    etat[cle] = {**nouvel, "le": maintenant.date().isoformat()}
    # On oublie l'état de plus de deux jours
    limite = (maintenant.date() - timedelta(days=2)).isoformat()
    etat = {c: v for c, v in etat.items() if v.get("le", "") >= limite}
    if not essai:
        FICHIER_ETAT.write_text(json.dumps(etat, ensure_ascii=False), encoding="utf-8")
    print(f"{len(abonnements)} abonnement(s), {envoyes} alerte(s) envoyée(s){' (essai : rien envoyé)' if essai else ''}.")
    return 0


def charger_cle():
    """La clé privée VAPID, lue nous-mêmes (au format PEM) : on accepte les deux noms possibles du fichier."""
    from py_vapid import Vapid
    for chemin in (CLE_PRIVEE, CLE_PRIVEE.with_name("private_key.pem")):
        if chemin.exists():
            return Vapid.from_file(str(chemin))
    raise FileNotFoundError(f"Clé privée introuvable : {CLE_PRIVEE} (voir la création des clés, avec vapid --gen)")


_cle = None


def envoyer(abonnement, titre, corps, url, blob, expire=None, tag=None):
    """Envoie une notification. Si le téléphone n'existe plus (adresse expirée), on efface son abonnement.
    Une erreur sur un envoi n'arrête jamais les autres : on la note, et on réessaiera au prochain passage."""
    global _cle
    from pywebpush import webpush, WebPushException
    try:
        _cle = _cle or charger_cle()
        message = {"titre": titre, "corps": corps, "url": url, "expire": expire}
        if tag:
            message["tag"] = tag
        webpush(subscription_info=abonnement, data=json.dumps(message),
                vapid_private_key=_cle, vapid_claims={"sub": SITE}, ttl=3600)
        return True
    except WebPushException as erreur:
        statut = getattr(erreur.response, "status_code", None)
        if statut in (404, 410):
            blob.delete()
            print("   Adresse expirée : abonnement effacé.")
        else:
            print(f"   Envoi impossible ({statut}) : {erreur}")
        return False
    except Exception as erreur:                                   # la clé, le réseau… : on continue avec les autres
        print(f"   Envoi impossible : {erreur}")
        return False


if __name__ == "__main__":
    sys.exit(main())
