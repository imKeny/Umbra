# portraits.py — télécharge + met en cache les portraits des personnages (wiki officiel).
# Un seul rôle : fournir un fichier image par personnage (cache dans PORTRAIT_DIR).
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

import config

API = "https://deadbydaylight.wiki.gg/api.php"


def _get(url, retries=5):
    # le wiki limite les requêtes (HTTP 429) : on attend un peu et on réessaie.
    delay = 1.0
    last = None
    for attempt in range(retries):
        req = urllib.request.Request(url, headers={"User-Agent": "DBD-Unlocker/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(delay)
                delay = min(delay * 2, 8)
                continue
            raise
        except urllib.error.URLError as e:
            last = e
            if attempt < retries - 1:
                time.sleep(delay)
                delay = min(delay * 2, 8)
                continue
            raise
    raise last


def path_for(key):
    return os.path.join(config.PORTRAIT_DIR, str(key) + ".png")


def _api(params):
    return json.loads(_get(API + "?" + urllib.parse.urlencode(params)).decode("utf-8"))


def _page_content(name):
    """Wikitext de la page du personnage. On suit les redirections : « The Trapper »
    pointe vers « Evan MacMillan », « The Wraith » vers « Philip Ojomo », etc., et
    c'est la page cible qui contient les vraies images."""
    data = _api({"action": "query", "prop": "revisions", "rvprop": "content",
                 "redirects": 1, "titles": name, "format": "json"})
    for page in data.get("query", {}).get("pages", {}).values():
        revs = page.get("revisions", [])
        if revs:
            return revs[0].get("*", "")
    return ""


def _find_portrait(name, key):
    """Choisit le portrait du personnage dans son wikitext.

    Les noms de personnages ne correspondent pas aux fichiers (templates génériques
    « AF/CCxxx charSelect portrait »), mais le vrai portrait contient l'itemId ou le
    nom du personnage (« K33 TheXenomorph Portrait.png », « TR_charPreview.png »,
    « The Wraith Portrait Render.png »). On note donc : Portrait > charPreview >
    Render, puis correspondance itemId / mots du nom, avec une pénalité pour le
    bruit (armes, icônes, HUD, musique).
    """
    content = _page_content(name)
    if not content:
        return None
    name_words = [w.lower() for w in name.split() if len(w) > 2]
    key_l = (key or "").lower()
    best, best_score = None, -1
    # on s'arrête aux retours à la ligne / «|» / «]» : un nom de fichier n'en contient pas,
    # sinon la capture avalait plusieurs références File: d'un seul coup.
    for match in re.finditer(r"File:([^\n\r|\]]+)", content):
        title = match.group(1).strip()
        low = title.lower()
        if not (low.endswith(".png") or low.endswith(".jpg")
                or low.endswith(".webp")):
            continue
        score = 0
        # Images du jeu (« store ») : elles montrent le VISAGE du personnage
        # (rendus officiels de la boutique). On les prioritise — vérifié en
        # regardant les images (The Artist, Alan Wake, Eleven, Trapper, Nurse).
        if "store" in low and "background" not in low:
            score += 16
        # Priorité : le VRAI portrait du personnage (tête / buste), pas un accessoire.
        if "portrait" in low:
            score += 14
        if "charpreview" in low or "charselect" in low:
            score += 12
        if "preview" in low or "render" in low:
            score += 8
        if "head" in low or "bust" in low or "face" in low or "profile" in low:
            score += 8
        # tk.PhotoImage (stdlib) ne lit que PNG/GIF : on privilégie le PNG.
        if low.endswith(".png"):
            score += 8
        elif low.endswith(".webp"):
            score -= 8
        if key_l and key_l in low:
            score += 3
        compressed = low.replace(" ", "").replace("_", "")
        for w in name_words:
            if w in compressed:
                score += 4
        # Pénalité : accessoires et bruit — ce n'est pas la tête du personnage
        # (arme, pouvoir, objet, icône, masque, HUD, musique, carte, lore, bannière,
        #  fond d'écran, key-art…). Le « storeBackground » est un fond, pas le perso.
        for kw in ("weapon", "power", "offering", "addon", "attachment",
                   "emote", "sticker", "banner", "badge", "logo", "perk",
                   "icon", "mask", "hud", "music", "map", "bloodweb", "shrine",
                   "catalog", "token", "symbol", "gallery", "sound",
                   "lore", "keyart", "background"):
            if kw in low:
                score -= 6
        if low.endswith(".ogg"):
            score -= 20
        if score > best_score:
            best_score, best = score, title
    return best if best_score > 0 else None


def _image_url(title):
    full = title if title.startswith("File:") else "File:" + title
    data = _api({"action": "query", "prop": "imageinfo", "iiprop": "url",
                 "titles": full, "format": "json"})
    for page in data.get("query", {}).get("pages", {}).values():
        ii = page.get("imageinfo")
        if ii:
            return ii[0].get("url")
    return None


_FACE_WORDS = ("portrait", "charpreview", "charselect", "preview", "render",
               "head", "bust", "face", "profile")


def _looks_like_portrait(title, name, key):
    """True si l'image montre un vrai visage/portrait du personnage (et non un
    icône générique, un fond ou une arme)."""
    low = title.lower()
    if any(w in low for w in _FACE_WORDS):
        return True
    if "store" in low and "background" not in low:
        compressed = low.replace(" ", "").replace("_", "")
        if key and key.lower() in compressed:
            return True
        for w in [x.lower() for x in (name or "").split() if len(x) > 2]:
            if w in compressed:
                return True
    return False


def _canonical_portrait(name, key):
    """Nom canonique du portrait sur le wiki : « K45 TheTerrifier Portrait.png ».
    Il existe souvent même quand la page du personnage n'a pas de vraie image
    (seulement une icône générique, un fond ou une arme)."""
    if not name or not key:
        return None
    return "%s %s Portrait.png" % (key, re.sub(r"\s+", "", name))


def ensure(name, key):
    """Télécharge le portrait vers PORTRAIT_DIR/<key>.png ; retourne le chemin ou ''."""
    if not name or not key:
        return ""
    dest = path_for(key)
    if os.path.isfile(dest):
        return dest
    try:
        title = _find_portrait(name, key)
        # Repli : si la sélection de la page n'est pas un vrai portrait/visage
        # (icône générique « IconHelp store », fond, arme…), on essaie le
        # portrait canonique « <clé> <Nom> Portrait.png ».
        if not title or not _looks_like_portrait(title, name, key):
            std = _canonical_portrait(name, key)
            if std and _image_url(std):
                title = std
        if not title:
            return ""
        url = _image_url(title)
        if not url:
            return ""
        os.makedirs(config.PORTRAIT_DIR, exist_ok=True)
        blob = _get(url)
        with open(dest, "wb") as f:
            f.write(blob)
        return dest
    except (OSError, urllib.error.URLError, ValueError):
        return ""