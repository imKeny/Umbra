# update.py — Vérification de mise à jour (source : GitHub).
# Un seul rôle : demander au dépôt GitHub la dernière version publiée et dire
# si la version locale est ancienne. Réutilisable plus tard (base pour d'autres
# fonctions, ex. le récupérateur de mot de passe). Stdlib pure.
#
# Source choisie par l'utilisateur : GitHub, dépôt PUBLIC « imKeny/umbra » où
# l'exe est publié (le projet principal imKeny/DBD-Unlocker reste privé).
# Action choisie : notifier + proposer le téléchargement (câblé dans gui_light).
import json
import urllib.error
import urllib.request

REPO = "imKeny/Umbra"
API_LATEST = "https://api.github.com/repos/{0}/releases/latest".format(REPO)
RELEASES_URL = "https://github.com/{0}/releases".format(REPO)
USER_AGENT = "umbra-light"


def _fetch(url, token="", timeout=8):
    headers = {"User-Agent": USER_AGENT,
               "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = "Bearer {0}".format(token)
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def latest_release(token=""):
    """(tag, url) de la dernière release publiée, ou (None, None) si aucune ou
    inaccessible (réseau coupé, dépôt privé sans jeton). Ne lève jamais."""
    try:
        data = json.loads(_fetch(API_LATEST, token))
        tag = data.get("tag_name")
        url = data.get("html_url") or RELEASES_URL
        return (tag, url)
    except (urllib.error.URLError, OSError, ValueError):
        return (None, None)


def _parse_version(tag):
    """« v1.2.0 » -> (1, 2, 0). Ignore les préfixes non numériques."""
    parts = []
    for chunk in str(tag).strip().lstrip("vV").split("."):
        num = ""
        for ch in chunk:
            if ch.isdigit():
                num += ch
            else:
                break
        parts.append(int(num) if num else 0)
    return tuple(parts)


def check(local_version, token=""):
    """Retourne (nouvelle_disponible, tag, url).
    nouvelle_disponible=True si la version publiée est plus récente que locale.
    Si la source est inaccessible (pas de réseau, dépôt privé sans jeton),
    nouvelle_disponible=False : on n'alarme pas à tort."""
    tag, url = latest_release(token)
    if not tag:
        return (False, None, url or RELEASES_URL)
    try:
        newer = _parse_version(tag) > _parse_version(local_version)
    except Exception:
        newer = False
    return (newer, tag, url or RELEASES_URL)