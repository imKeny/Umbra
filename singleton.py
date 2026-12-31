# singleton.py — Garde anti-doublon : UNE seule instance du cheat à la fois.
# Un seul rôle : au démarrage du cheat, détecter les instances DÉJÀ ouvertes
# (GUI + leurs surveilleurs), les fermer, puis s'enregistrer ; à la sortie, se
# désinscrire.
#
# Motif (2026-12-28) : plusieurs cheats ouverts en même temps ->
#   (a) surface vue par EAC amplifiée (chaque instance avec injection mappe le
#       pilote kdmapper + injecte la probe DLL ; EAC voit ces maps),
#   (b) conflit sur le port 8464 du proxy (seule la 1re instance binds),
#   (c) accumulation de surveilleurs orphelins.
# L'utilisateur demande une sécurité « intelligente » : si une version tourne déjà,
# la fermer (ou prévenir). Choix retenu : FERMER automatiquement les anciennes
# instances + journal clair (aucun clic requis). Réversible : ce module n'est pas
# indispensable (le cheat marche sans), il suffit de ne pas appeler acquire().
#
# Mécanisme : fichier de verrou DATA_DIR/instances.json =
#   {"instances": [{"gui": <pid>, "watchdog": <pid|null>}, ...]}.
# Stdlib pure (ctypes + json + atexit).
import atexit
import ctypes
import json
import os

import config

_LOCK = os.path.join(config.DATA_DIR, "instances.json")

_STILL_ACTIVE = 259                 # GetExitCodeProcess : code d'un processus vivant
_QUERY_LIMITED_INFORMATION = 0x1000
_TERMINATE = 0x0001


def _pid_alive(pid):
    """Le processus PID existe-t-il encore ? (GetExitCodeProcess == STILL_ACTIVE).
    En cas de doute (erreur), on considère « vivant » -> on ne tue pas."""
    try:
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not h:
            return False
        try:
            code = ctypes.c_ulong()
            k32.GetExitCodeProcess(h, ctypes.byref(code))
            return code.value == _STILL_ACTIVE
        finally:
            k32.CloseHandle(h)
    except (OSError, AttributeError, ValueError):
        return True


def _terminate(pid):
    """Termine le processus PID (TerminateProcess). True si le terminate est envoyé."""
    try:
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(_TERMINATE | _QUERY_LIMITED_INFORMATION, False, int(pid))
        if not h:
            return False
        try:
            return bool(k32.TerminateProcess(h, 0))
        finally:
            k32.CloseHandle(h)
    except (OSError, AttributeError):
        return False


def _read():
    """Lit la liste des instances enregistrées. Retourne [] si absent/corrompu."""
    try:
        with open(_LOCK, "r", encoding="utf-8") as f:
            data = json.load(f)
        out = []
        for rec in data.get("instances", []):
            if isinstance(rec, dict):
                out.append({"gui": rec.get("gui"), "watchdog": rec.get("watchdog")})
        return out
    except (OSError, ValueError):
        return []


def _write(records):
    try:
        os.makedirs(config.DATA_DIR, exist_ok=True)
        with open(_LOCK, "w", encoding="utf-8") as f:
            json.dump({"instances": records}, f)
    except OSError:
        pass


def acquire(log=None):
    """Ferme les instances DÉJÀ ouvertes (sauf nous), s'enregistre, se désinscrit
    à la sortie. Retourne (gui_fermes, watch_fermes). `log(msg)` optionnel.

    - On ne tue jamais notre propre processus.
    - Les PIDs morts sont purgés du fichier.
    - Un surveilleur orphelin (dont la GUI est morte) est tué avec sa GUI."""
    me = os.getpid()
    records = _read()
    gui_closed, watch_closed = [], []
    keep = []
    for rec in records:
        gui = rec.get("gui")
        watch = rec.get("watchdog")
        if gui == me:
            keep.append(rec)            # relancement : on se garde tel quel
            continue
        if gui is not None and _pid_alive(gui):
            _terminate(gui)
            gui_closed.append(gui)
        if watch is not None and _pid_alive(watch):
            _terminate(watch)
            watch_closed.append(watch)
        # GUI morte -> enregistrement purgé (son surveilleur, s'il survit, est tué).
    if not any(r.get("gui") == me for r in keep):
        keep.append({"gui": me, "watchdog": None})
    _write(keep)
    atexit.register(release)
    if (gui_closed or watch_closed) and log is not None:
        log("[doublon] %d ancienne(s) instance(s) fermée(s) — GUI: %s / surveilleurs: %s"
            % (len(gui_closed), gui_closed, watch_closed))
    return gui_closed, watch_closed


def set_watchdog(watchdog_pid):
    """Enregistre le PID du surveilleur de NOTRE instance (pour le fermer proprement
    quand une prochaine instance nous remplace)."""
    me = os.getpid()
    records = _read()
    for rec in records:
        if rec.get("gui") == me:
            rec["watchdog"] = watchdog_pid
    _write(records)


def release():
    """Se désregistre à la sortie (atexit). Idempotent."""
    me = os.getpid()
    _write([r for r in _read() if r.get("gui") != me])