# lifecycle.py — Version LÉGÈRE (umbra.light) : cycle de vie du proxy.
# Un seul rôle : gérer le proxy système, le nettoyage et le lancement du jeu.
# RIEN d'autre : pas de surveilleur externe (thread interne suffit), pas de
# rapport stealth, pas d'audit-run — ils restent dans le projet principal.
import atexit
import os
import subprocess
import threading
import time
import winreg

import config
import pinning
import state
from audit import audit_summary
from proxy import start_proxy


_ORIG_PROXY_SERVER = None  # proxy de l'utilisateur, sauvé avant notre activation


def set_system_proxy(enable):
    global _ORIG_PROXY_SERVER
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                         r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
                         0, winreg.KEY_READ | winreg.KEY_SET_VALUE)
    ours = f"{config.PROXY_HOST}:{config.PROXY_PORT}"
    if enable:
        try:
            current = winreg.QueryValueEx(key, "ProxyServer")[0]
        except OSError:
            current = None
        # On ne sauve que s'il s'agit d'un vrai proxy utilisateur (pas un résidu
        # pointant vers notre port).
        if current and current != ours:
            _ORIG_PROXY_SERVER = current
        winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, ours)
        # Contournement : ces hôtes passent en DIRECT (ne touchent pas notre
        # proxy). Seul bhvrdbd.com (le jeu) le traverse. -> fermer ne ripple pas
        # le reste du PC.
        winreg.SetValueEx(key, "ProxyOverride", 0, winreg.REG_SZ,
                          ";".join(config.PROXY_BYPASS))
    else:
        winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 0)
        try:
            current = winreg.QueryValueEx(key, "ProxyServer")[0]
        except OSError:
            current = None
        if _ORIG_PROXY_SERVER:
            # Machine arrière : on remet le proxy de l'utilisateur.
            winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, _ORIG_PROXY_SERVER)
            _ORIG_PROXY_SERVER = None
        elif current == ours:
            # Résidu pointant vers notre port mort -> supprimé (rien ne reste).
            try:
                winreg.DeleteValue(key, "ProxyServer")
            except OSError:
                pass
    winreg.CloseKey(key)


def recover_stale_proxy():
    """Nettoie un proxy système PÉRIMÉ : resté actif (ProxyEnable=1 vers notre
    port) alors que le proxy ne tourne pas — typique après un redémarrage du PC
    qui a tué le cheat sans nettoyage (Internet alors cassé). Renvoie True si
    un état périmé a été nettoyé."""
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Internet Settings")
        enable = winreg.QueryValueEx(key, "ProxyEnable")[0]
        server = winreg.QueryValueEx(key, "ProxyServer")[0]
        winreg.CloseKey(key)
    except OSError:
        return False
    ours = f"{config.PROXY_HOST}:{config.PROXY_PORT}"
    if enable and server == ours and state._SERVER is None:
        set_system_proxy(False)  # état périmé -> désactivé proprement
        return True
    return False


def _proxy_alive():
    """Teste si le serveur proxy local écoute vraiment sur notre port."""
    import socket
    try:
        s = socket.create_connection((config.PROXY_HOST, config.PROXY_PORT), timeout=2)
        s.close()
        return True
    except OSError:
        return False


def _system_proxy_points_to_us():
    """Lit le registre : le proxy système est-il activé ET pointant vers NOTRE
    port ? (True seulement si c'est à nous qu'il est dû.)"""
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Internet Settings")
        enable = winreg.QueryValueEx(key, "ProxyEnable")[0]
        server = winreg.QueryValueEx(key, "ProxyServer")[0]
        winreg.CloseKey(key)
    except OSError:
        return False
    ours = f"{config.PROXY_HOST}:{config.PROXY_PORT}"
    return bool(enable) and server == ours


def _heal_dead_proxy():
    """Le proxy système pointe vers NOTRE port mais le serveur proxy est mort.
    On tente de REDÉMARRER le proxy ; sinon on désactive le proxy système ->
    l'Internet de toute la machine revient. Renvoie True si le proxy a été relancé."""
    old = state._SERVER
    if old is not None:
        for name in ("shutdown", "server_close"):
            try:
                getattr(old, name)()
            except Exception:
                pass
    restarted = False
    try:
        state._SERVER, _ = start_proxy()
        restarted = _proxy_alive()
    except Exception:
        restarted = False
    if restarted:
        state._log("[watchdog] serveur proxy mort -> REDÉMARRÉ (cheat + Internet OK).")
        return True
    try:
        set_system_proxy(False)
        state._log("[watchdog] proxy système actif mais serveur proxy mort -> "
                   "redémarrage échoué -> désactivé (Internet restauré).")
    except OSError:
        pass
    return False


def start_proxy_watchdog():
    """Surveille le proxy en arrière-plan (thread interne, pas de processus
    extra) : si le proxy système est activé vers NOTRE port alors que le serveur
    proxy ne répond plus, on le REDÉMARRE ; sinon on désactive le proxy système
    -> l'Internet de toute la machine revient. Tourne en thread daemon ;
    s'arrête quand state._CLEANED est mis à True."""
    def loop():
        while not state._CLEANED:
            time.sleep(3)
            if _system_proxy_points_to_us() and not _proxy_alive():
                _heal_dead_proxy()
    t = threading.Thread(target=loop, daemon=True)
    t.start()
    return t


def finalize():
    """Nettoyage idempotent : arrête le proxy, restaure le proxy système et
    restaure le pinning d'origine. Appelé à la fermeture ET via atexit, pour que
    le proxy système ne reste pas actif (pointant sur un port mort) si le
    logiciel est interrompu (Ctrl+C / fermeture)."""
    if state._CLEANED:
        return
    state._CLEANED = True
    if state._SERVER is not None:
        try:
            state._SERVER.shutdown()
        except Exception:
            pass
    try:
        set_system_proxy(False)
    except OSError:
        pass
    try:
        pinning.unpin()  # cheat OFF : pinning d'origine restauré (jeu normal)
    except OSError:
        pass
    # Certificat racine CONSERVÉ : on ne retire plus les traces à la sortie,
    # pour garder le MÊME certificat d'un lancement à l'autre.
    if state.AUDIT_ENABLED:
        audit_summary()
    print("[proxy] arrêté, proxy système restauré, pinning d'origine restauré, "
          "certificat racine conservé (inchangé d'un lancement à l'autre).")


def launch_game():
    """Lance DBD via Steam (steam://launch/<appid>) — plus fiable que l'exécutable
    seul. Rebond sur l'exécutable si le lancement Steam échoue."""
    try:
        os.startfile(f"steam://launch/{config.GAME_APPID}")
        state._log(f"[jeu] Dead by Daylight lancé via Steam (appid {config.GAME_APPID}).")
    except OSError:
        if os.path.exists(config.GAME_LAUNCHER):
            subprocess.Popen([config.GAME_LAUNCHER], cwd=config.GAME_DIR)
            state._log("[jeu] Dead by Daylight lancé (exécutable).")
        else:
            state._log(f"[jeu] introuvable : {config.GAME_LAUNCHER}")