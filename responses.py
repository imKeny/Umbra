# responses.py — Réponses fabriquées « tout débloqué ».
# Un seul rôle : précalculer une fois les réponses et router les API du jeu.
import json
import random
import time

import config
import state

# Réponses précalculées par prepare_responses()
BUILT_MARKET = None
BUILT_GET_ALL = None
BLOODWEB_TEMPLATE = None


def build_market(market):
    """Équivalent de MarketBuilder.WithCharacters + WithCosmetics (+Inventory).
    - Personnages : tous, ou seulement ceux de config.SELECTED_CHARACTERS.
    - Objets d'inventaire : config.ITEM_COUNT, ou tiré au sort si ITEM_COUNT_RANDOM.
    """
    unix = int(time.time())
    rnd = random.Random()
    items = []
    selected = config.SELECTED_CHARACTERS
    for ch in market["Characters"]:
        if selected is not None and ch["itemId"] not in selected:
            continue
        items.append({"lastUpdateAt": rnd.randint(unix - 1000, unix + 1000),
                      "objectId": ch["itemId"], "quantity": 1})
    for cos in market["Cosmetics"]:
        items.append({"lastUpdateAt": rnd.randint(unix - 1000, unix + 1000),
                      "objectId": cos, "quantity": 1})
    if config.BLOODWEB_EXPLOIT:
        for item in market["Inventory"]:
            # ITEM_COUNT_RANDOM : un count DIFFÉRENT tiré au sort pour chaque objet
            # (répartition varyée = look « naturel », plus discret si on stream).
            count = rnd.randint(1, 99) if config.ITEM_COUNT_RANDOM else config.ITEM_COUNT
            items.append({"lastUpdateAt": rnd.randint(unix - 1000, unix + 1000),
                          "objectId": item, "quantity": count})
    return json.dumps({"inventoryItems": items}, separators=(",", ":")).encode()


def build_get_all(market):
    """Équivalent du BeforeResponse sur /dbd-character-data/get-all.
    Prestige PAR personnage : config.PER_CHARACTER_PRESTIGE[characterName] si
    présent, sinon la valeur globale config.PRESTIGE.
    Portée (config.PRESTIGE_ALL) :
      True  -> TOUS les personnages reçoivent le prestige (global ou parperso).
      False -> SEULS les personnages explicitement réglés dans
               PER_CHARACTER_PRESTIGE reçoivent le prestige ; les autres gardent
               leur prestige d'origine (valeur du marché).
    """
    data = json.loads(json.dumps(market["CharactersData"]))
    per = config.PER_CHARACTER_PRESTIGE
    for entry in data["list"]:
        name = entry.get("characterName", "")
        if config.PRESTIGE_ALL:
            entry["prestigeLevel"] = per.get(name, config.PRESTIGE)
        elif name in per:
            entry["prestigeLevel"] = per[name]
        # PRESTIGE_ALL False + perso non réglé -> on garde le prestigeLevel d'origine.
        entry["bloodWebLevel"] = config.BLOODWEB_LEVEL
        # Héritage PAR personnage : config.PER_CHARACTER_LEGACY[name] sinon le global.
        entry["legacyPrestigeLevel"] = config.PER_CHARACTER_LEGACY.get(
            name, config.LEGACY_PRESTIGE)
    return json.dumps(data, separators=(",", ":")).encode()


def build_bloodweb(body):
    """Équivalent du BeforeResponse sur /dbd-character-data/bloodweb.
    Utilise le gabarit précalculé (BLOODWEB_TEMPLATE) : copie superficielle,
    pas de re-serialisation complète du marché à chaque requête.
    """
    char_name = ""
    if body:
        try:
            char_name = json.loads(body).get("characterName", "")
        except ValueError:
            pass
    template = dict(BLOODWEB_TEMPLATE)
    template["characterName"] = char_name
    return json.dumps(template, separators=(",", ":")).encode()


def prepare_responses():
    """Précalcule une seule fois les réponses fabriquées (après chargement du
    marché) afin d'éviter de re-sérialiser ~247 Ko à chaque requête interceptée.
    """
    global BUILT_MARKET, BUILT_GET_ALL, BLOODWEB_TEMPLATE
    BUILT_MARKET = build_market(state.MARKET)
    BUILT_GET_ALL = build_get_all(state.MARKET)
    template = json.loads(json.dumps(state.MARKET["CharacterData"]))
    template["characterItems"] = [{"itemId": item, "quantity": config.ITEM_COUNT}
                                 for item in state.MARKET["Inventory"]]
    template["prestigeLevel"] = config.PRESTIGE
    template["bloodWebLevel"] = config.BLOODWEB_LEVEL
    template["legacyPrestigeLevel"] = config.LEGACY_PRESTIGE
    template["characterName"] = ""
    BLOODWEB_TEMPLATE = template


def route(path, body, cache):
    """Renvoie (status, payload) si intercepté, sinon None (transfert direct).
    Les réponses statiques sont précalculées (BUILT_MARKET / BUILT_GET_ALL).
    """
    if config.UNLOCK_ALL and path.rstrip("/").endswith("/api/v1/dbd-inventories/all"):
        return 200, BUILT_MARKET
    if config.BLOODWEB_EXPLOIT:
        if "api/v1/dbd-character-data/get-all" in path:
            return 200, BUILT_GET_ALL
        if "api/v1/dbd-character-data/bloodweb" in path:
            return 200, build_bloodweb(body)
    if config.UNLOCK_ALL and "api/v1/dbd-player-card" in path:
        if path.endswith("/set"):
            cache["banner"] = body
            return 200, body
        if path.endswith("/get") and cache.get("banner"):
            return 200, cache["banner"]
    return None