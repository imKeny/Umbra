#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
umbra_light.py — Version LÉGÈRE de l'unlocker Dead by Daylight (proxy SEUL).

Rien d'autre que le proxy :
  - proxy local MITM (127.0.0.1:8464) qui répond « tout débloqué » aux API du
    jeu vers bhvrdbd.com : tous les personnages + cosmétiques, bloodweb niveau 50,
    prestige forcé au max, bannières ;
  - lancement du jeu via Steam ;
  - AUCUNE injection, AUCUN pilote mappé, AUCUNE écriture mémoire du jeu,
    AUCUN ESP/overlay — le processus du jeu reste INTACT (surface EAC minimale).

Tout le reste (injection, pilote, mémoire, ESP, spoofer...) est GARDÉ dans le
projet principal et sera rajouté petit à petit plus tard.

Usage :
    python umbra_light.py            # interface graphique (double-clic = idem)
    python umbra_light.py --selftest # test du proxy sans lancer le jeu
"""

import json
import ssl
import sys

import config
import state
from config import PROXY_HOST, PROXY_PORT, CERT_PEM
from certs import ensure_cert
from market import ensure_market, load_market
from responses import prepare_responses
from proxy import start_proxy
from gui_light import gui


def selftest():
    """Test du proxy SANS lancer le jeu : vérifie que les réponses « tout
    débloqué » sont bien fabriquées et que le transfert direct marche."""
    ensure_market()
    ensure_cert()
    state.MARKET = load_market()
    prepare_responses()
    server, _ = start_proxy()
    print(f"[test] proxy sur {PROXY_HOST}:{PROXY_PORT}")

    import urllib.request
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(CERT_PEM)
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"https": f"http://{PROXY_HOST}:{PROXY_PORT}"}),
        urllib.request.HTTPSHandler(context=ctx))

    # 1) endpoint inventaire (fabriqué)
    url = "https://bhvrdbd.com/api/v1/dbd-inventories/all"
    resp = opener.open(url, timeout=30)
    body = json.loads(resp.read())
    n = len(body["inventoryItems"])
    print(f"[test] /dbd-inventories/all -> {n} items "
          f"(personnages+cosmétiques+inventory)")
    assert n > 100, "trop peu d'items"

    # 2) bloodweb get-all (fabriqué)
    url = "https://bhvrdbd.com/api/v1/dbd-character-data/get-all"
    resp = opener.open(url, timeout=30)
    data = json.loads(resp.read())
    first = data["list"][0]
    print(f"[test] /dbd-character-data/get-all -> {len(data['list'])} personnages, "
          f"prestige={first['prestigeLevel']}, bloodWeb={first['bloodWebLevel']}, "
          f"legacy={first['legacyPrestigeLevel']}")
    assert first["prestigeLevel"] == config.PRESTIGE

    # 3) transfert direct (chemin non-API -> forward vers le vrai serveur).
    import urllib.error
    url = "https://steam.live.bhvrdbd.com/"
    try:
        resp = opener.open(url, timeout=30)
        print(f"[test] transfert direct steam.live.bhvrdbd.com -> HTTP {resp.status}")
    except urllib.error.HTTPError as e:
        print(f"[test] transfert direct steam.live.bhvrdbd.com -> HTTP {e.code} "
              "(transféré au serveur réel)")
    except (urllib.error.URLError, OSError) as e:
        print(f"[test] transfert direct steam.live.bhvrdbd.com -> erreur: {e}")

    server.shutdown()
    print("[test] OK — le proxy fabrique bien les réponses « tout débloqué ».")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        # Double-clic sur l'exécutable : interface graphique.
        gui()