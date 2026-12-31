# market.py — Données de marché locales (source principale).
# Un seul rôle : garantir et charger les JSON de dbd_market/.
import json
import os
from urllib.request import ProxyHandler, Request, build_opener

import config

# La source en ligne rejette le User-Agent par défaut de urllib (HTTP 403) ; un
# User-Agent personnalisé passe (200). Vérifié 2026-12-24.
MARKET_UA = "DBD-Unlocker"


def _download(name):
    """Télécharge un fichier de marché : User-Agent personnalisé (la source en ligne
    renvoie 403 sinon) + proxy système ignoré (fonctionne même proxy éteint)."""
    req = Request(config.MARKET_API.format(name), headers={"User-Agent": MARKET_UA})
    opener = build_opener(ProxyHandler({}))
    return opener.open(req, timeout=60).read()


def ensure_market():
    """Les fichiers locaux dbd_market/ sont la source principale ; l'unlocker
    fonctionne hors ligne. La source en ligne n'est qu'un secours OPTIONNEL.
    """
    os.makedirs(config.MARKET_DIR, exist_ok=True)
    missing = [n for n in config.MARKET_FILES
               if not os.path.exists(os.path.join(config.MARKET_DIR, f"{n}.json"))]
    if not missing:
        return
    print(f"[market] fichiers locaux manquants : {', '.join(missing)}")
    for name in missing:
        try:
            print(f"[market] secours : téléchargement {name}.json (source en ligne) ...")
            data = _download(name)
            with open(os.path.join(config.MARKET_DIR, f"{name}.json"), "wb") as f:
                f.write(data)
        except OSError as exc:
            print(f"[market] {name}.json indisponible : {exc}")


def load_market():
    market = {}
    for name in config.MARKET_FILES:
        path = os.path.join(config.MARKET_DIR, f"{name}.json")
        with open(path, "r", encoding="utf-8") as f:
            market[name] = json.load(f)
    return market


def refresh_market():
    """Auto-mise à jour : re-télécharge TOUS les fichiers de
    marché depuis la source en ligne (écrase les fichiers locaux avec les dernières
    données du jeu). Renvoie le nombre de fichiers mis à jour."""
    ok = 0
    for name in config.MARKET_FILES:
        try:
            data = _download(name)
            with open(os.path.join(config.MARKET_DIR, f"{name}.json"), "wb") as f:
                f.write(data)
            ok += 1
        except OSError as exc:
            print(f"[market] {name}.json : échec de mise à jour : {exc}")
    print(f"[market] mise à jour : {ok}/{len(config.MARKET_FILES)} fichiers OK.")
    return ok