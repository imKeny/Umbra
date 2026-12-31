# gui_light.py — Version LÉGÈRE (umbra.light) : interface avec LA BASE.
# Un seul rôle : afficher le statut du proxy + LA BASE de déblocage (la même
# base que l'exécutable principal, SANS injection) + lancer le jeu.
# RIEN d'injection : pas de pilote, pas de mémoire, pas d'ESP, pas de moonwalk,
# pas de spoofer — tout cela reste dans le projet principal (à rajouter plus tard).
# La base est aussi lisible/éditable à la main via ma_base.json (persist_light).
import atexit
import json
import os
import queue
import threading
import time

import config
import names_fr
import persist_light
import pinning
import portraits
import state
import singleton
import update
from certs import ensure_cert
from lifecycle import (finalize, launch_game, recover_stale_proxy,
                       set_system_proxy, start_proxy_watchdog)
from market import ensure_market, load_market, refresh_market
from proxy import start_proxy
from responses import prepare_responses

# Version de cette build légère (incrémenter à chaque correction).
LIGHT_VERSION = "1.0"

# ---- Palette FOG PANEL (sombre + accents rouges) ----
BG        = "#0d0f14"
PANEL     = "#141821"
CARD      = "#191e28"
BORDER    = "#242b36"
FG        = "#e8eaed"
MUTED     = "#9aa3af"
ACCENT    = "#d4455a"
ACCENT_HI = "#e2586b"
OK        = "#4cd98b"
LOGBG     = "#0a0d12"


def gui():
    """Interface LÉGÈRE : statut proxy + base de déblocage + « Lancer DBD »."""
    import tkinter as tk

    root = tk.Tk()
    root.title("Umbra — Dead by Daylight")
    # Position habituelle (2e écran, en bas à gauche de celui-ci).
    root.geometry("980x720+2560+941")
    root.minsize(720, 540)
    root.configure(bg=BG)

    # File d'actualisation UI : toute mise à jour venant d'un thread
    # d'arrière-plan passe par cette file (vidée par le thread principal).
    _ui_q = queue.Queue()

    # icône (frozen-aware : icon.ico embarqué dans _MEIPASS par le spec).
    _ico = os.path.join(config.WORKSPACE, "icon.ico")
    if os.path.exists(_ico):
        try:
            root.iconbitmap(_ico)
        except tk.TclError:
            pass

    status = tk.StringVar(value="Initialisation…")

    # ---------- en-tête ----------
    head = tk.Frame(root, bg=PANEL, padx=14, pady=10,
                    highlightbackground=BORDER, highlightthickness=1)
    head.pack(fill="x")
    tk.Label(head, text="◆", fg=ACCENT, bg=PANEL,
              font=("Segoe UI", 13, "bold")).pack(side="left")
    tk.Label(head, text="UMBRA", font=("Segoe UI", 14, "bold"),
              fg=FG, bg=PANEL).pack(side="left", padx=6)
    # Pas de version affichée (le « v6 » était pour nous ; le client n'en a pas besoin).
    # LIGHT_VERSION reste en interne (ligne 28) pour le suivi de build.
    tk.Label(head, text="Proxy local · sans injection",
              font=("Segoe UI", 9), fg=MUTED, bg=PANEL).pack(side="left", padx=10)

    # ---------- panneau de statut clair (pensé pour le client) ----------
    panel = tk.Frame(root, bg=PANEL, padx=14, pady=10,
                     highlightbackground=BORDER, highlightthickness=1)
    panel.pack(fill="x", padx=14, pady=(10, 0))
    row1 = tk.Frame(panel, bg=PANEL)
    row1.pack(fill="x")
    dot = tk.Label(row1, text="●", fg=MUTED, bg=PANEL, font=("Segoe UI", 13))
    dot.pack(side="left")
    tk.Label(row1, textvariable=status, font=("Segoe UI", 12, "bold"),
              fg=FG, bg=PANEL).pack(side="left", padx=8)
    # Pas de détection du compte (« Compte : BANNI / non banni ») — retiré.
    # Témoin « mise à jour » (à droite) : visible seulement si une version plus
    # récente est publiée sur GitHub ; cliquable -> ouvre la page des releases.
    update_label = tk.Label(row1, text="", fg=OK, bg=PANEL,
                            font=("Segoe UI", 10, "bold"), cursor="hand2")
    update_label.pack(side="right")
    _update_url = [None]

    def _open_releases():
        if _update_url[0]:
            import webbrowser
            try:
                webbrowser.open(_update_url[0])
            except Exception:
                pass

    update_label.bind("<Button-1>", lambda e: _open_releases())

    def refresh_status():
        """Panneau de statut clair : témoin du proxy (vert = proxy actif)."""
        dot.configure(fg=OK if state._SERVER is not None else ACCENT)
        root.after(2000, refresh_status)

    # ---------- zone d'options défilante (LA BASE) ----------
    opt_scroll = tk.Canvas(root, bg=BG, highlightthickness=0)
    opt_scroll.pack(fill="both", expand=True, padx=14, pady=(10, 6))
    opt_inner = tk.Frame(opt_scroll, bg=BG)
    opt_scroll.create_window((0, 0), window=opt_inner, anchor="nw")
    opt_inner.bind("<Configure>",
                   lambda e: opt_scroll.configure(scrollregion=opt_scroll.bbox("all")))

    def _opt_wheel(e):
        opt_scroll.yview_scroll(int(-e.delta / 120) * 2, "units")

    opt_scroll.bind("<MouseWheel>", _opt_wheel)

    def card(parent, title):
        f = tk.Frame(parent, bg=CARD, highlightbackground=BORDER,
                     highlightthickness=1)
        f.pack(fill="x", pady=(0, 10))
        tk.Label(f, text=title, fg=ACCENT, bg=CARD,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(8, 2), padx=10)
        inner = tk.Frame(f, bg=CARD)
        inner.pack(fill="x", padx=10, pady=(0, 8))
        return inner

    def _apply_scalar(attr, value):
        setattr(config, attr, value)
        persist_light.save()
        if state.MARKET is not None:
            prepare_responses()

    def checkbox(parent, text, var, attr, note=None):
        if note:
            tk.Label(parent, text=note, fg=MUTED, bg=CARD,
                     font=("Segoe UI", 8)).pack(anchor="w", pady=(0, 2))

        def _cmd():
            _apply_scalar(attr, bool(var.get()))

        cb = tk.Checkbutton(parent, text=text, variable=var, bg=CARD, fg=FG,
                            activebackground=CARD, activeforeground=FG,
                            selectcolor=ACCENT, font=("Segoe UI", 9), command=_cmd)
        cb.pack(anchor="w", pady=2)
        return cb

    def spinrow(parent, label, attr, lo, hi, width=6):
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x", pady=2)
        tk.Label(row, text=label, fg=FG, bg=CARD,
                 font=("Segoe UI", 9)).pack(side="left", padx=(0, 6))
        var = tk.StringVar(value=str(getattr(config, attr)))

        def _apply(*_a):
            try:
                val = max(lo, min(hi, int(float(var.get()))))
            except ValueError:
                return
            _apply_scalar(attr, val)

        ent = tk.Entry(row, textvariable=var, width=width, bg=PANEL, fg=FG,
                       insertbackground=FG, relief="flat", bd=4, justify="center",
                       font=("Segoe UI", 9))
        ent.pack(side="left")
        var.trace_add("write", _apply)
        return ent

    # NOTE : « tout débloquer » + « bloodweb / prestige au max » + niveau bloodweb
    # sont la BASE (toujours actifs : UNLOCK_ALL, BLOODWEB_EXPLOIT, BLOODWEB_LEVEL) —
    # pas de cases visibles, tout est débloqué de base. Le prestige ET l'héritage
    # se règlent PAR personnage (section ci-dessous). Le prestige global ne fait
    # pas doublon : c'est seulement le valeur par défaut des personnages non réglés.

    # ---- 1. Objets d'inventaire ----
    c3 = card(opt_inner, "Objets d'inventaire")
    spinrow(c3, "Nombre d'objets (1-999) :", "ITEM_COUNT", 1, 999)
    v_rand = tk.BooleanVar(value=config.ITEM_COUNT_RANDOM)
    checkbox(c3, "Aléatoire", v_rand, "ITEM_COUNT_RANDOM")

    # ---- 2. Prestige & héritage par personnage (Tueurs / Survivants) ----
    c7 = card(opt_inner, "Prestige & héritage par personnage")
    tk.Label(c7, text="Prestige (0-100) et PRESTIGE D'HÉRITAGE (champ « H », 0-3) "
                      "de CHAQUE personnage. "
                      "Sans réglage = valeur par défaut.",
             fg=MUTED, bg=CARD, font=("Segoe UI", 8)).pack(anchor="w", pady=(0, 6))

    v_prestige_all = tk.BooleanVar(value=config.PRESTIGE_ALL)
    checkbox(c7, "Prestige pour TOUS les personnages "
                 "(décoché = seulement les réglés)", v_prestige_all, "PRESTIGE_ALL")

    def _set_char_prestige(name, value):
        config.PER_CHARACTER_PRESTIGE[name] = int(value)
        if state.MARKET is not None:
            prepare_responses()
        persist_light.save()

    def _set_char_legacy(name, value):
        config.PER_CHARACTER_LEGACY[name] = int(value)
        if state.MARKET is not None:
            prepare_responses()
        persist_light.save()

    # zone défilante : DEUX blocs indépendants — Tueurs à gauche, Survivants à droite.
    # Chacun a sa PROPRE molette : on défile une catégorie sans que l'autre bouge.
    def _make_scroll_col(parent, padx):
        cv = tk.Canvas(parent, bg=CARD, highlightthickness=0, height=320)
        cv.pack(side="left", fill="x", expand=True, padx=padx)
        inner = tk.Frame(cv, bg=CARD)
        cv.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>",
                   lambda e: cv.configure(scrollregion=cv.bbox("all")))
        return cv, inner

    cols_frame = tk.Frame(c7, bg=CARD)
    cols_frame.pack(fill="x")
    cv_l, inner_l = _make_scroll_col(cols_frame, (0, 12))
    cv_r, inner_r = _make_scroll_col(cols_frame, (0, 0))

    def _load_characters():
        path = os.path.join(config.MARKET_DIR, "Characters.json")
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return []

    chars = _load_characters()
    # Index >= 2^28 (268435456) = tueur ; sinon survivant (marché local).
    killers = [c for c in chars if int(c.get("Index", "0")) >= 268435456]
    survivors = [c for c in chars if int(c.get("Index", "0")) < 268435456]

    _portrait_rows = []
    _AVATAR_PX = 44  # taille UNIFORME des avatars (carré, px)

    def _avatar_image(path):
        """Portrait recadré au carré puis redimensionné à _AVATAR_PX : tous les
        avatars ont la MÊME taille et restent reconnaissables.
        Recadrage centré vers le HAUT (0.5, 0.4) : on privilégie la TÊTE / le buste
        du personnage (pas le torse ni un accessoire). (demande client)
        Pillow si dispo ; sinon repli stdlib (sous-échantillonnage par la largeur,
        tailles libres)."""
        try:
            from PIL import Image, ImageOps
        except ImportError:
            try:
                im = tk.PhotoImage(file=path)
                return im.subsample(max(1, im.width() // _AVATAR_PX))
            except tk.TclError:
                return None
        try:
            im = Image.open(path)
            im = ImageOps.fit(im, (_AVATAR_PX, _AVATAR_PX), centering=(0.5, 0.4))
            norm_dir = os.path.join(config.PORTRAIT_DIR, "norm")
            os.makedirs(norm_dir, exist_ok=True)
            norm = os.path.join(norm_dir, os.path.basename(path))
            im.save(norm)
            return tk.PhotoImage(file=norm)
        except (OSError, ValueError, tk.TclError):
            return None

    def _set_portrait(entry):
        pimg, key, _name, _img, _pv, _lv = entry
        path = portraits.path_for(key)
        if os.path.isfile(path):
            im = _avatar_image(path)
            if im is not None:
                pimg.configure(image=im, width=0, height=0, text="")
                entry[3] = im

    def _add_row(parent, c):
        key = c.get("itemId", "")
        name = c.get("Name", "")
        # Tueur (Index >= 2^28) : afficher le nom français (wiki officielle FR),
        # sinon le nom anglais. La recherche de l'image utilise toujours le nom
        # anglais (Characters.json), donc le portrait n'est pas affecté.
        if int(c.get("Index", "0")) >= 268435456:
            fr = names_fr.killer_fr(name)
            if fr:
                name = fr
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x", pady=2)
        pimg = tk.Label(row, bg=BORDER, fg=FG, width=3,
                        font=("Segoe UI", 10, "bold"))
        pimg.pack(side="left", padx=(0, 6))
        tk.Label(row, text=name, fg=FG, bg=CARD, width=16,
                 anchor="w", font=("Segoe UI", 8)).pack(side="left")
        pv = tk.StringVar(value=str(int(
            config.PER_CHARACTER_PRESTIGE.get(key, config.PRESTIGE))))
        lv = tk.StringVar(value=str(int(
            config.PER_CHARACTER_LEGACY.get(key, config.LEGACY_PRESTIGE))))
        entry = [pimg, key, name, None, pv, lv]
        _set_portrait(entry)
        if entry[3] is None:
            pimg.configure(text=str(name[:1]).upper())
        _portrait_rows.append(entry)

        def _apply(k=key, v=pv):
            try:
                val = int(float(v.get()))
            except ValueError:
                return
            val = max(0, min(100, val))
            _set_char_prestige(k, val)

        ent = tk.Entry(row, textvariable=pv, width=4, bg=PANEL, fg=FG,
                       insertbackground=FG, relief="flat", bd=4,
                       justify="center", font=("Segoe UI", 9))
        ent.pack(side="left")
        pv.trace_add("write", lambda *a: _apply())

        v100 = tk.BooleanVar(value=(
            config.PER_CHARACTER_PRESTIGE.get(key) == 100))

        def _toggle100(k=key, v=pv, b=v100):
            if b.get():
                v.set("100")

        tk.Checkbutton(row, text="P100", variable=v100, command=_toggle100,
                       fg=FG, bg=CARD, selectcolor=ACCENT, activebackground=CARD,
                       activeforeground=FG, font=("Segoe UI", 8)
                       ).pack(side="left", padx=(6, 0))

        # Héritage PAR personnage (0-3) — champ « H ».
        def _apply_legacy(k=key, v=lv):
            try:
                val = int(float(v.get()))
            except ValueError:
                return
            val = max(0, min(3, val))
            _set_char_legacy(k, val)

        tk.Label(row, text="H:", fg=MUTED, bg=CARD,
                 font=("Segoe UI", 8)).pack(side="left", padx=(6, 2))
        lent = tk.Entry(row, textvariable=lv, width=3, bg=PANEL, fg=FG,
                        insertbackground=FG, relief="flat", bd=4,
                        justify="center", font=("Segoe UI", 9))
        lent.pack(side="left")
        lv.trace_add("write", lambda *a: _apply_legacy())

    def _column_header(parent):
        """Entête de colonne (haut des DEUX colonnes) : précise que le champ « H »
        = prestige d'héritage. (demande client : « juste le H, on ne sait pas quoi »)"""
        hrow = tk.Frame(parent, bg=CARD)
        hrow.pack(fill="x", pady=(0, 4))
        tk.Label(hrow, text=" " * 22, bg=CARD, font=("Segoe UI", 8)).pack(side="left")
        tk.Label(hrow, text="Prestige", fg=MUTED, bg=CARD,
                 font=("Segoe UI", 8, "bold")).pack(side="left")
        tk.Label(hrow, text="P100", fg=MUTED, bg=CARD,
                 font=("Segoe UI", 8)).pack(side="left", padx=(8, 0))
        tk.Label(hrow, text="Prestige d'héritage", fg=MUTED, bg=CARD,
                 font=("Segoe UI", 8, "bold")).pack(side="left", padx=(8, 0))

    def _add_section(title, items, parent):
        tk.Label(parent, text=title.upper(), fg=ACCENT, bg=CARD,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(6, 2))
        _column_header(parent)
        for c in items:
            _add_row(parent, c)

    def _download_portraits():
        for c in chars:
            portraits.ensure(c.get("Name", ""), c.get("itemId", ""))
        # Rafraîchissement via la file (appliqué par le thread principal) : pas
        # d'appel tkinter direct depuis ce thread d'arrière-plan.
        _ui_q.put(("portrait", None))

    threading.Thread(target=_download_portraits, daemon=True).start()

    if chars:
        _add_section("Tueurs", killers, inner_l)
        _add_section("Survivants", survivors, inner_r)
    else:
        tk.Label(inner_l, text="Marché local absent — la mise à jour se fait "
                               "automatiquement au prochain démarrage.",
                 fg=MUTED, bg=CARD, font=("Segoe UI", 8)).pack(anchor="w")

    # la molette doit faire défiler la liste même au-dessus d'une rangée (sinon les
    # rangées « avalent » l'événement). Chaque bloc a sa PROPRE molette.
    def _bind_col_wheel(cv, inner):
        def handler(e):
            cv.yview_scroll(int(-e.delta / 120) * 2, "units")

        cv.bind("<MouseWheel>", handler, add=True)

        def walk(widget):
            widget.bind("<MouseWheel>", handler, add=True)
            for child in widget.winfo_children():
                walk(child)

        walk(inner)

    _bind_col_wheel(cv_l, inner_l)
    _bind_col_wheel(cv_r, inner_r)

    # ---- La liste des personnages s'ADAPTE à la taille de la fenêtre ----
    # Les colonnes remplissent l'espace disponible : plein écran = liste la plus
    # grande possible (pas de limite fixe). (demande client)
    def _fit_columns(*_a):
        try:
            above = cols_frame.winfo_rooty() - opt_inner.winfo_rooty()
            avail = opt_scroll.winfo_height() - above - 8
        except tk.TclError:
            return
        if avail > 150:
            cv_l.configure(height=int(avail))
            cv_r.configure(height=int(avail))

    root.bind("<Configure>", lambda e: root.after(60, _fit_columns))
    root.after(700, _fit_columns)

    # ---- Pinning SSL : AUTOMATIQUE (pas de carte visible) ----
    # Notre racine est épinglée quand le proxy est actif, pinning d'origine
    # restauré quand il est stoppé. Les contrôles MANUELS (débogage) sont dans
    # la zone masquée « Détails techniques ».
    def pin_now():
        try:
            ok = pinning.pin_our_root()
            _log(f"[pinning] pin (notre racine) : {'OK' if ok else 'échec'}")
            status.set("Pinning : notre racine (proxy ON)")
        except OSError as exc:
            _log(f"[pinning] erreur : {exc}")

    def unpin_now():
        try:
            ok = pinning.unpin()
            _log(f"[pinning] unpin (d'origine) : {'OK' if ok else 'échec'}")
            status.set("Pinning : d'origine (proxy OFF)")
        except OSError as exc:
            _log(f"[pinning] erreur : {exc}")

    # ---- Marché : mise à jour AUTO au démarrage (câblée dans le démarrage) ----
    # Pas de bouton « Mettre à jour le marché » : la mise à jour se fait toute
    # seule au démarrage (AUTO_UPDATE_MARKET=True).
    refresh_status()

    # ---------- journal technique (MASQUÉ par défaut — « Détails techniques ») ----------
    log_frame = tk.Frame(root, bg=BG)
    text = tk.Text(log_frame, bg=LOGBG, fg=FG, relief="flat", height=6,
                   font=("Consolas", 9), state="disabled",
                   highlightbackground=BORDER, highlightthickness=1)
    text.pack(fill="x")
    # Contrôles de pinning MANUELS (débogage) dans la zone masquée.
    pin_row = tk.Frame(log_frame, bg=BG)
    pin_row.pack(fill="x", pady=(6, 0))
    tk.Button(pin_row, text="Pinner notre racine", command=pin_now, bg="#191e28",
              fg=FG, activebackground=CARD, activeforeground=FG, relief="flat",
              padx=8, pady=5, font=("Segoe UI", 9), highlightthickness=0,
              cursor="hand2").pack(side="left", padx=(0, 6))
    tk.Button(pin_row, text="Restaurer l'origine", command=unpin_now, bg="#191e28",
              fg=FG, activebackground=CARD, activeforeground=FG, relief="flat",
              padx=8, pady=5, font=("Segoe UI", 9), highlightthickness=0,
              cursor="hand2").pack(side="left")
    # Pas de bouton « Détails techniques » (demande client) : le journal technique
    # reste masqué (zone interne, pas pour le client). Les contrôles de pinning
    # manuels (débogage) restent dans log_frame.

    def _log(msg):
        _ui_q.put(msg)

    def drain():
        while True:
            try:
                msg = _ui_q.get_nowait()
            except queue.Empty:
                break
            if isinstance(msg, tuple) and msg[0] == "portrait":
                for entry in _portrait_rows:
                    _set_portrait(entry)
                continue
            if isinstance(msg, tuple) and msg[0] == "update":
                _newer, _tag, _url = msg[1], msg[2], msg[3]
                _update_url[0] = _url
                if _newer:
                    update_label.configure(text="Mise à jour dispo · Télécharger")
                else:
                    update_label.configure(text="")
                continue
            text.configure(state="normal")
            text.insert("end", msg + "\n")
            text.see("end")
            text.configure(state="disabled")
        root.after(200, drain)

    state.GUI_LOG = _log

    # ---------- boutons d'action ----------
    # NB : le pady en tuple doit passer par pack() (un Frame tkinter refuse
    # « expected screen distance » sur un tuple — bug vu le 2026-12-31).
    act = tk.Frame(root, bg=BG, padx=14)
    act.pack(fill="x", pady=(6, 12))

    def _hover(b, base, hi):
        b.bind("<Enter>", lambda e: b.configure(bg=hi))
        b.bind("<Leave>", lambda e: b.configure(bg=base))

    def mkbtn(parent, text, cmd, color=ACCENT):
        hi = ACCENT_HI if color == ACCENT else "#343a46"
        b = tk.Button(parent, text=text, command=cmd, bg=color, fg="#ffffff",
                      activebackground=hi, activeforeground="#ffffff",
                      relief="flat", padx=12, pady=8,
                      font=("Segoe UI", 10, "bold"), highlightthickness=0,
                      cursor="hand2")
        _hover(b, color, hi)
        b.pack(side="left", padx=(0, 8))
        return b

    def _wait_proxy_ready(timeout=20.0):
        """Attend que le proxy ÉCOUTE sur 8464 avant de lancer le jeu."""
        import socket
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                socket.create_connection((config.PROXY_HOST, config.PROXY_PORT),
                                         timeout=0.5).close()
                return True
            except OSError:
                time.sleep(0.2)
        return False

    def launch():
        def _go():
            # Re-pin avant chaque lancement (évite l'erreur 8012 si le pak a
            # été re-téléchargé par Steam).
            try:
                if pinning.pin_our_root():
                    _log("[pinning] racine épinglée avant lancement.")
            except OSError as exc:
                _log(f"[pinning] re-pin : {exc}")
            if not _wait_proxy_ready():
                _log("[jeu] proxy pas prêt après 20 s — lancement quand même.")
            launch_game()
            _log("[jeu] lancé — proxy seul, rien d'autre (pas d'injection).")
        threading.Thread(target=_go, daemon=True).start()

    def toggle_proxy():
        if state._SERVER is not None:
            try:
                state._SERVER.shutdown()
            except Exception:
                pass
            state._SERVER = None
            set_system_proxy(False)
            try:
                pinning.unpin()
                _log("[pinning] pinning d'origine restauré (proxy OFF).")
            except OSError:
                pass
            status.set("Proxy arrêté")
            _log("[proxy] arrêté, proxy système restauré.")
        else:
            state._SERVER, _ = start_proxy()
            state._CLEANED = False
            set_system_proxy(True)
            start_proxy_watchdog()
            try:
                pinning.pin_our_root()
                _log("[pinning] notre racine épinglée (proxy ON).")
            except OSError:
                pass
            status.set("Proxy actif — tout débloqué")
            _log("[proxy] actif.")

    def reset_defaults():
        d = persist_light.defaults()
        # La base « tout débloqué » reste (UNLOCK_ALL/BLOODWEB/BLOODWEB_LEVEL).
        config.PRESTIGE = d["prestige_global"]
        config.PRESTIGE_ALL = d["prestige_tous"]
        config.LEGACY_PRESTIGE = d["prestige_heritage"]
        config.ITEM_COUNT = d["objets"]["nombre"]
        config.ITEM_COUNT_RANDOM = d["objets"]["aleatoire"]
        config.PER_CHARACTER_PRESTIGE = dict(d["personnages"])
        config.PER_CHARACTER_LEGACY = dict(d["heritage"])
        # Rafraîchir les champs affichés (les traces relancent _apply).
        v_prestige_all.set(d["prestige_tous"])
        v_rand.set(d["objets"]["aleatoire"])
        for entry in _portrait_rows:
            entry[4].set(str(int(
                config.PER_CHARACTER_PRESTIGE.get(entry[1], config.PRESTIGE))))
            entry[5].set(str(int(
                config.PER_CHARACTER_LEGACY.get(entry[1], config.LEGACY_PRESTIGE))))
        persist_light.save()
        if state.MARKET is not None:
            prepare_responses()
        _log("[base] réinitialisée aux valeurs par défaut.")

    def on_close():
        # Vraie fermeture : on arrête le proxy, restaure le proxy système et le
        # pinning d'origine, puis on quitte. Le proxy ne cantonne QUE le jeu
        # (liste de contournement : le reste du PC passe en direct), donc fermer
        # ne ripple pas le reste de l'ordinateur.
        finalize()
        root.destroy()

    mkbtn(act, "Lancer DBD", launch)
    mkbtn(act, "Proxy : stopper / démarrer", toggle_proxy, CARD)
    mkbtn(act, "Réinitialiser la base", reset_defaults, CARD)

    # ---------- démarrage ----------
    def bootstrap():
        try:
            recover_stale_proxy()
            singleton.acquire(log=state._log)
            ensure_market()
            if config.AUTO_UPDATE_MARKET:
                refresh_market()
            ensure_cert()
            state.MARKET = load_market()
            if persist_light.apply():
                _log(f"[base] {config.BASE_FILE} chargé (valeurs de la base).")
            prepare_responses()
            state._SERVER, _ = start_proxy()
            set_system_proxy(True)
            start_proxy_watchdog()
            try:
                if pinning.pin_our_root():
                    _log("[pinning] notre racine épinglée (proxy ON).")
            except OSError:
                pass
            atexit.register(finalize)
            status.set("Proxy actif — tout débloqué")
            _log(f"[proxy] actif sur {config.PROXY_HOST}:{config.PROXY_PORT} — "
                 "tout débloqué (personnages + cosmétiques + bloodweb + prestige).")
            _log("[light] proxy seul : aucune injection, aucun pilote, aucune écriture mémoire.")

            # Vérification de mise à jour (asynchrone, ne bloque pas le démarrage).
            # Source : dépôt public imKeny/umbra. Si une version plus récente est
            # publiée, on affiche le témoin « Mise à jour dispo · Télécharger ».
            def _check_update():
                newer, tag, url = update.check(LIGHT_VERSION)
                _ui_q.put(("update", newer, tag, url))
                if newer:
                    _log(f"[maj] nouvelle version publiée : {tag}")
            threading.Thread(target=_check_update, daemon=True).start()
        except Exception as exc:
            status.set("Erreur de démarrage")
            _log(f"[erreur] {exc}")

    root.protocol("WM_DELETE_WINDOW", on_close)
    threading.Thread(target=bootstrap, daemon=True).start()
    drain()
    root.mainloop()
