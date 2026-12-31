# state.py — Version LÉGÈRE (umbra.light) : état partagé entre les modules.
# Un seul rôle : garder les variables utilisées par plusieurs fichiers au même
# endroit, pour éviter les imports circulés. (Pas de champs d'injection : cette
# version n'en a pas — ils restent dans le projet principal.)
MARKET = None        # chargé au démarrage par load_market()
_SERVER = None       # serveur proxy courant (pour finalize)
_CLEANED = False     # évite un double nettoyage (finalize)
GUI_LOG = None       # callback (tkinter) pour rediriger les messages
_REBUILD_HOOK = None # rappel pour recaler les réponses après un changement d'option
AUDIT_ENABLED = False
AUDIT_RECORDS = []   # (horodatage, type, methode, chemin, statut)
# (Pas de champ BANNED : la détection du compte a été retirée.)


def _log(msg):
    """Affiche un message sur stdout et, si l'interface est active, dans son journal."""
    print(msg)
    if GUI_LOG is not None:
        try:
            GUI_LOG(msg)
        except Exception:
            pass