# config.py — Version LÉGÈRE (umbra.light) : constantes du proxy, du déblocage
# et du jeu. Un seul rôle : la configuration.
# RIEN d'autre que le proxy : pas d'injection, pas de pilote, pas de mémoire,
# pas d'ESP, pas de spoofer. Les options de mémoire/ESP du projet principal
# (EB_*, INJECT_*, CHEAT_MODE) ne sont PAS ici — elles restent dans le projet
# principal et seront rajoutées petit à petit plus tard.
import os
import sys

# --- Proxy ---
PROXY_HOST = "127.0.0.1"
PROXY_PORT = 8464
INTERCEPT_FRAGMENTS = ("bhvrdbd.com",)   # hôtes interceptés (fragment du hostname)
# False : seul bhvrdbd.com est intercepté (MITM), le reste est TUNNELÉ
# (transparence TLS -> Internet général intact). Réglage validé par test.
INTERCEPT_ALL = False

# --- Contournement du proxy système (cantonne le proxy au jeu) ---
# Ces hôtes IGNORENT notre proxy : ils passent en DIRECT. Seul bhvrdbd.com (le
# jeu) traverse le proxy. Ainsi fermer l'Unlocker ne ripple pas le reste du PC
# (Claude Code, navigateur, YouTube, etc. restent en direct). Séparateur « ; ».
PROXY_BYPASS = ("anthropic.com", "claude.ai", "google.com", "youtube.com",
                "microsoft.com", "localhost", "127.0.0.1", "<local>")

# --- Options de déblocage (le SEUL cheat de cette version) ---
# Jeu actuel (refonte du Prestige, Patch 6.1.0) : Levels 1..50, Prestige 0..100.
UNLOCK_ALL = True          # débloquer tous les personnages + cosmétiques
BLOODWEB_EXPLOIT = True    # bloodweb / prestige au maximum
# Valeurs vérifiées sur le wiki officiel (deadbydaylight.wiki.gg) :
#   Levels 1..50 (max 50) ; Prestige 0..100 (max 100).
PRESTIGE = 100             # prestige forcé au MAX (0..100)
BLOODWEB_LEVEL = 50        # niveau bloodweb forcé au MAX (1..50)
LEGACY_PRESTIGE = 3        # prestige legacy forcé (max 3)
ITEM_COUNT = 3             # quantité d'objets d'inventaire
ITEM_COUNT_RANDOM = False  # si True, chaque objet reçoit un count DIFFÉRENT (1..99)
SELECTED_CHARACTERS = None      # None = tous ; sinon liste d'itemIds
PER_CHARACTER_PRESTIGE = {}     # {characterName: niveau 0..100}
PER_CHARACTER_LEGACY = {}       # {characterName: héritage 0..3} (sinon LEGACY_PRESTIGE)
PRESTIGE_ALL = True             # True = tous ; False = seulement les réglés



# --- Jeu ---
# Détection automatique du dossier du jeu : chemin Steam lu depuis le registre.
import winreg  # noqa: E402  (stdlib, toléré)


def _steam_dir_from_registry():
    """Chemin d'installation Steam lu depuis le registre (HKCU puis HKLM)."""
    for hive, sub in (
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam"),
    ):
        try:
            with winreg.OpenKey(hive, sub) as k:
                exe = winreg.QueryValueEx(k, "SteamExe")[0]
            return os.path.dirname(exe)
        except OSError:
            continue
    return None


def find_game_dir():
    """Détecte le dossier « Dead by Daylight ». Retourne le chemin ou None."""
    candidates = []
    steam_dir = _steam_dir_from_registry()
    if steam_dir:
        candidates.append(os.path.join(steam_dir, "steamapps", "common",
                                       "Dead by Daylight"))
    candidates.append(
        r"C:\Program Files (x86)\Steam\steamapps\common\Dead by Daylight")
    for lib in (r"C:\SteamLibrary", r"D:\SteamLibrary", r"E:\SteamLibrary",
                r"C:\Steam", r"D:\Steam", r"E:\Steam",
                r"C:\Program Files\Steam", r"C:\Program Files (x86)\Steam"):
        candidates.append(os.path.join(lib, "steamapps", "common",
                                       "Dead by Daylight"))
    for c in candidates:
        if c and os.path.isdir(c):
            return c
    return None


GAME_DIR = find_game_dir() or \
    r"C:\Program Files (x86)\Steam\steamapps\common\Dead by Daylight"
GAME_LAUNCHER = os.path.join(GAME_DIR, "DeadByDaylight.exe")
GAME_APPID = "381210"   # appid Steam de Dead by Daylight

# --- Chemins de travail ---
WORKSPACE = (sys._MEIPASS if getattr(sys, "frozen", False)
             else os.path.dirname(os.path.abspath(__file__)))
MARKET_DIR = os.path.join(WORKSPACE, "dbd_market")
# MÊME dossier de données que le projet principal : même certificat (pas de
# réinstallation), même pinning, même audit.
DATA_DIR = os.path.join(
    os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "DBDUnlocker")
CERT_PEM = os.path.join(DATA_DIR, "cert.pem")
KEY_PEM = os.path.join(DATA_DIR, "key.pem")
CERT_CER = os.path.join(DATA_DIR, "cert.cer")
ROOT_PEM = os.path.join(DATA_DIR, "root.pem")
ROOT_KEY = os.path.join(DATA_DIR, "root.key")
ROOT_CER = os.path.join(DATA_DIR, "root.cer")
CERT_CN = "DBD Unlocker Root"
# Fichiers bundle CA lus par le jeu (OpenSSL) : on y ajoute notre racine.
BUNDLE_FILES = [
    r"C:\Windows\cert.pem",
    os.path.join(GAME_DIR, "DeadByDaylight", "Content", "Certificates", "cacert.pem"),
]
# Couverture : apex + sous-domaines mono-niveau + wildcards réels de bhvrdbd.com.
CERT_SANS = ("bhvrdbd.com", "*.bhvrdbd.com",
             "*.live.bhvrdbd.com", "*.stage.bhvrdbd.com",
             "*.cert.bhvrdbd.com", "*.ptb.bhvrdbd.com")
CAPTURE_RESPONSES = False
CAPTURE_RESPONSE_BYTES = 2000

AUDIT_LOG = os.path.join(DATA_DIR, "audit.log")
PORTRAIT_DIR = os.path.join(DATA_DIR, "portraits")
# Base éditable de l'utilisateur (tout débloquer, prestige, bloodweb, héritage,
# objets, personnages) : fichier lu/écrit par persist_light.py, synchronisé avec
# les contrôles de l'interface. Éditable à la main.
BASE_FILE = os.path.join(DATA_DIR, "ma_base.json")

# --- Secours OPTIONNEL : données de marché locales = source principale. ---
MARKET_API = "https://eclipsed.top/api/light/MarketFile/{}"
MARKET_FILES = ["MarketEmpty", "CharactersData", "CharacterData",
                "Characters", "Cosmetics", "Inventory"]
# Mise à jour AUTO du marché au démarrage : activée par défaut, SANS option
# visible (câblée dans le démarrage de l'interface).
AUTO_UPDATE_MARKET = True