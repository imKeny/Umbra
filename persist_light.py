# persist_light.py — Version LÉGÈRE (umbra.light) : mémoire de la BASE entre
# sessions. Un seul rôle : lire/écrire DATA_DIR/ma_base.json <-> config.
# La BASE = ce que l'utilisateur veut : tout débloquer, prestige global (0-100),
# prestige PAR personnage, bloodweb (1-50), héritage (0-3), objets (nombre +
# aléatoire). Le fichier est éditable à la main ; l'interface l'écrit à chaque
# changement (synchronisation dans les deux sens : l'interface lit au démarrage).
import json
import os

import config

# Options scalaires de la base : (clé JSON, attribut config).
_SCALARS = (
    ("tout_debloquer", "UNLOCK_ALL"),
    ("bloodweb", "BLOODWEB_EXPLOIT"),
    ("prestige_global", "PRESTIGE"),
    ("prestige_tous", "PRESTIGE_ALL"),
    ("bloodweb_niveau", "BLOODWEB_LEVEL"),
    ("prestige_heritage", "LEGACY_PRESTIGE"),
)

# Valeurs par défaut ORIGINALES, capturées à l'import (avant apply()). Sert au
# bouton « réinitialiser ».
_DEFAULTS = {k: getattr(config, a) for k, a in _SCALARS}
_DEFAULTS["objets"] = {"nombre": config.ITEM_COUNT,
                       "aleatoire": config.ITEM_COUNT_RANDOM}
_DEFAULTS["personnages"] = dict(config.PER_CHARACTER_PRESTIGE)
_DEFAULTS["heritage"] = dict(config.PER_CHARACTER_LEGACY)


def defaults():
    """Copie des valeurs par défaut originales (pour « réinitialiser »)."""
    d = dict(_DEFAULTS)
    d["objets"] = dict(_DEFAULTS["objets"])
    d["personnages"] = dict(_DEFAULTS["personnages"])
    d["heritage"] = dict(_DEFAULTS["heritage"])
    return d


def collect():
    """Construit le dict de la base depuis config (valeurs courantes)."""
    d = {k: getattr(config, attr, None) for k, attr in _SCALARS}
    d["objets"] = {"nombre": config.ITEM_COUNT,
                   "aleatoire": config.ITEM_COUNT_RANDOM}
    # personnages : {itemId (= characterName du marché) : prestige 0-100}
    d["personnages"] = dict(config.PER_CHARACTER_PRESTIGE)
    # héritage par personnage : {itemId : héritage 0-3}
    d["heritage"] = dict(config.PER_CHARACTER_LEGACY)
    return d


def save():
    """Écrit ma_base.json. Silencieux si échec."""
    try:
        os.makedirs(config.DATA_DIR, exist_ok=True)
        with open(config.BASE_FILE, "w", encoding="utf-8") as f:
            json.dump(collect(), f, indent=2, ensure_ascii=False)
    except OSError:
        pass


def apply():
    """Recharge ma_base.json dans config. True si un fichier a été lu."""
    try:
        with open(config.BASE_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return False
    if not isinstance(d, dict):
        return False
    for k, attr in _SCALARS:
        if d.get(k) is not None:
            setattr(config, attr, d[k])
    obj = d.get("objets")
    if isinstance(obj, dict):
        try:
            config.ITEM_COUNT = max(1, min(999, int(obj.get("nombre",
                                                            config.ITEM_COUNT))))
        except (TypeError, ValueError):
            pass
        if isinstance(obj.get("aleatoire"), bool):
            config.ITEM_COUNT_RANDOM = obj["aleatoire"]
    pcp = d.get("personnages")
    if isinstance(pcp, dict):
        clean = {}
        for k, v in pcp.items():
            try:
                clean[str(k)] = max(0, min(100, int(v)))
            except (TypeError, ValueError):
                pass
        config.PER_CHARACTER_PRESTIGE = clean
    hcp = d.get("heritage")
    if isinstance(hcp, dict):
        clean = {}
        for k, v in hcp.items():
            try:
                clean[str(k)] = max(0, min(3, int(v)))
            except (TypeError, ValueError):
                pass
        config.PER_CHARACTER_LEGACY = clean
    return True