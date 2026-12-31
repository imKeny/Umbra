# audit.py — Journal des requêtes (interceptées vs transférées).
# Un seul rôle : journaliser et résumer les requêtes du proxy.
from datetime import datetime

import config
import state


def audit(method, path, kind, status, sample=b""):
    """Journalise une requête : interceptée (fabriquée) ou transférée (réelle).
    But : vérifier qu'aucun endpoint ne trahit le déblocage et découvrir les
    endpoints réellement appelés par le jeu. Écrit dans AUDIT_LOG + résumé.
    `sample` = échantillon de la réponse réelle (transférées), journalisé si
    config.CAPTURE_RESPONSES (recherche de schémas)."""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    state.AUDIT_RECORDS.append((ts, kind, method, path, status))
    line = f"{ts}  {kind:<10}  {method} {path} -> {status}"
    if state.AUDIT_ENABLED:
        try:
            with open(config.AUDIT_LOG, "a", encoding="utf-8") as f:
                f.write(line + "\n")
                if kind == "transféré" and sample and config.CAPTURE_RESPONSES:
                    text = sample.decode("utf-8", errors="replace")
                    f.write("    réponse: "
                            + text[:config.CAPTURE_RESPONSE_BYTES] + "\n")
        except OSError:
            pass
    print(f"[proxy] {method} {path} -> {kind} ({status})")


def audit_summary():
    """Résumé : endpoints interceptés vs transférés (découverte + contrôle)."""
    intercepted = sorted({p for _, k, _, p, _ in state.AUDIT_RECORDS if k == "intercepté"})
    forwarded = sorted({p for _, k, _, p, _ in state.AUDIT_RECORDS if k == "transféré"})
    print("\n[audit] résumé des requêtes :")
    print(f"[audit] total : {len(state.AUDIT_RECORDS)}")
    print(f"[audit] interceptés (fabriqués, {len(intercepted)} endpoints uniques) :")
    for p in intercepted:
        print(f"[audit]   INTERCEPTÉ {p}")
    print(f"[audit] transférés (réels, {len(forwarded)} endpoints uniques) :")
    for p in forwarded:
        print(f"[audit]   TRANSFÉRÉ  {p}")
    print(f"[audit] journal : {config.AUDIT_LOG}")