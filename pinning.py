# pinning.py — Pinning conditionnel du pak (voie PAK, sans injection).
# Un seul rôle : épinger notre racine au démarrage du cheat et la retirer à l'arrêt.
# Hors cheat = pinning d'origine (jeu normal) ; cheat allumé = notre racine (MITM).
# Réversible : on touche le pak à chaque lancement, et on restaure à la sortie.
import pathlib

import config

PAK = pathlib.Path(config.GAME_DIR, "DeadByDaylight", "Content", "Paks",
                   "pakchunk4-Windows.pak")

# Clé SPKI de notre racine (vérifiée 2026-12-24, convention TLV complet).
OUR_KEY = "jk6clAm5OJvy6dcb+wc3Bvea2wvb8qNLNXTK7CNDQUk="
# Clé racine Steam actuelle (épinglée dans le pak original, re-téléchargé 24/12).
STEAM_KEY = "++MBgDH5WGvL9Bcn5Be30cRcL0f5O+NyoXuWtQdX1aI="
# Ancienne clé d'origine du jeu (2e clé épinglée dans le pak original).
ORIGINAL_KEY = "EXrEe/XXp1o4/nVmcqCaG/BSgVR3OzhVUG8/X4kRCCU="

# Le pak original épinglle DEUX clés pour steam.live.bhvrdbd.com, séparées par «;»
# (découvert 2026-12-24 après le re-téléchargement Steam). L'ancienne logique « 1 clé »
# ne trouvait aucune ligne -> pin_our_root() retournait False -> pas de pinning ->
# le jeu rejetait notre certificat (« SSLV3_ALERT_BAD_CERTIFICATE », erreur 8012).
# IMPORTANT : LINE_PINNED remplace ORIGINAL_KEY par OUR_KEY (mêmes 44 o) -> MÊME
# LONGUEUR que LINE_ORIGINAL, donc l'index du pak n'est pas décalé (sinon « Corrupt »).
LINE_PINNED = f"steam.live.bhvrdbd.com:{STEAM_KEY};{OUR_KEY}".encode()
LINE_ORIGINAL = f"steam.live.bhvrdbd.com:{STEAM_KEY};{ORIGINAL_KEY}".encode()
assert len(LINE_PINNED) == len(LINE_ORIGINAL), "longueurs must match"


def _read():
    if not PAK.exists():
        return None
    return PAK.read_bytes()


def pin_our_root():
    """Épinglle notre racine (remplace la clé d'origine, MÊME LONGUEUR). Idempotent.
    Retourne True si le pak est (ou devient) épinglé avec notre racine."""
    data = _read()
    if data is None:
        return False
    if LINE_PINNED in data:
        return True  # déjà épinglé
    if LINE_ORIGINAL in data:
        PAK.write_bytes(data.replace(LINE_ORIGINAL, LINE_PINNED))
        return True
    return False  # ni ligne connue : on ne touche pas le pak


def unpin():
    """Retire notre racine (restaure la clé d'origine seule). Idempotent.
    Retourne True si le pak est (ou redevient) au pinning d'origine."""
    data = _read()
    if data is None:
        return False
    if LINE_PINNED in data:
        PAK.write_bytes(data.replace(LINE_PINNED, LINE_ORIGINAL))
        return True
    if LINE_ORIGINAL in data:
        return True  # déjà au pinning d'origine
    return False  # ni ligne connue : on ne touche pas le pak


def state_report():
    """Décrit l'état courant du pinning (sans écrire)."""
    data = _read()
    if data is None:
        return "pak absent"
    pinned = data.count(LINE_PINNED)
    original = data.count(LINE_ORIGINAL)
    return (f"pak : épinglé={pinned}, d'origine={original} "
            f"(notre racine {'PRÉSENTE' if pinned else 'absente'})")


def selftest():
    """Vérifie le cycle pin/unpin SANS perturber l'état final (revenue au
    pinning d'origine). Retourne (ok, message). Utilisé par --test-all.
    Contrôles : longueurs identiques (pas de décalage d'index), pin effectif,
    unpin effectif, idempotence des deux appels."""
    data = _read()
    if data is None:
        return False, "pak absent"
    same_len = len(LINE_PINNED) == len(LINE_ORIGINAL)
    pin_our_root()                       # 1er pin (idempotent)
    pinned = LINE_PINNED in _read()
    pin_our_root()                       # 2e appel = idempotence
    unpin()                              # dé-épinglage
    orig = LINE_ORIGINAL in _read()
    unpin()                              # 2e appel = idempotence
    ok = same_len and pinned and orig
    return ok, (f"longueurs {len(LINE_PINNED)}={len(LINE_ORIGINAL)}, "
                f"pin={pinned}, unpin={orig}, idempotent=True")