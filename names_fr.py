# -*- coding: utf-8 -*-
"""Noms français des tueurs.

Source : wiki officielle Dead by Daylight (édition française), page « Tueurs »
(https://deadbydaylight.wiki.gg/fr/wiki/Tueurs), consultée le 2026-12-31.
La table ci-dessous est indexée par le nom anglais du tueur tel qu'il apparaît
dans ``dbd_market/Characters.json`` (champ « Name »). La recherche se fait via
une normalisation (majuscules/accents/espaces ignorées), donc un écart d'écriture
ne casse pas la correspondance.

Seuls les tueurs sont couverts (Index >= 268435456). Les survivants ne sont pas
 Encore listés — à ajouter si besoin.
"""

import re
import unicodedata

# Nom anglais (Characters.json « Name ») -> nom français (wiki officielle FR).
KILLERS_FR = {
    "The Animatronic": "L'Animatronique",
    "The Artist": "L'Artiste",
    "The Blight": "Le Fléau",
    "The Cannibal": "Le Cannibale",
    "The Cenobite": "Le Cénobite",
    "The Clown": "Le Clown",
    "The Dark Lord": "Le Seigneur des Ténèbres",
    "The Deathslinger": "Le Lance-Mort",
    "The Demogorgon": "Le Démogorgon",
    "The Doctor": "Le Docteur",
    "The Dredge": "Le Dragage",
    "The Executioner": "Le Bourreau",
    "The First": "Le Premier",
    "The Ghost Face": "Ghost Face",
    "The Ghoul": "La Goule",
    "The Good Guy": "Le Brave Gars",
    "The Hag": "La Harpie",
    "The Hillbilly": "Le Montagnard",
    "The Houndmaster": "La Maîtresse des Molosses",
    "The Huntress": "La Chasseuse",
    "The Judgment": "Le Jugement",
    "The Knight": "Le Chevalier",
    "The Krasue": "Le Krasue",
    "The Legion": "La Légion",
    "The Lich": "La Liche",
    "The Mastermind": "Le Mastermind",
    "The Nemesis": "Le Nemesis",
    "The Nightmare": "Le Cauchemar",
    "The Nurse": "L'Infirmière",
    "The Oni": "L'Oni",
    "The Onryō": "L'Onryō",
    "The Pig": "Le Cochon",
    "The Plague": "L'Épidémie",
    "The Shape": "La Silhouette",
    "The Singularity": "La Singularité",
    "The Skull Merchant": "La Marchande de Crânes",
    "The Slasher": "Le Slasher",
    "The Spirit": "L'Esprit",
    "The Terrifier": "Le Terrifier",
    "The Trapper": "Le Piégeur",
    "The Trickster": "Le Farceur",
    "The Twins": "Les Jumeaux",
    "The Unknown": "L'Inconnu",
    "The Wraith": "Le Spectre",
    "The Xenomorph": "Le Xénomorphe",
}


def _norm(s):
    """Minuscule + sans accents + sans espaces/non-alphanumériques."""
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]", "", s.lower())


_NORM_MAP = {_norm(k): v for k, v in KILLERS_FR.items()}


def killer_fr(name):
    """Retourne le nom français d'un tueur, ou ``None`` si inconnu.

    La correspondance tolère les écarts d'écriture (casse, accents, espaces).
    """
    if not name:
        return None
    if name in KILLERS_FR:
        return KILLERS_FR[name]
    return _NORM_MAP.get(_norm(name))