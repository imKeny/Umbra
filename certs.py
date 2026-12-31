# certs.py — Certificats via openssl + confiance Windows (enracinement).
# Un seul rôle : garantir un certificat MITM, l'ajouter au magasin racine et
# aux bundles CA du jeu (confiance sans injection).
import os
import re
import subprocess

import config
from certgen_pure import make_cert, _pem

_SUBPROCESS_RUN = subprocess.run
_NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW : masque la fenêtre console


def _run(cmd, **kw):
    kw.setdefault("creationflags", _NO_WINDOW)
    return _SUBPROCESS_RUN(cmd, **kw)


def _gen_cert_openssl_files():
    """Génère une chaîne MITM à deux niveaux via openssl dans DATA_DIR :
    racine CA auto-signée (root.*) + feuille signée par la racine ; cert.pem
    contient la chaîne complète [feuille, racine]. Retourne True si OK.

    La racine est signée avec NOTRE clé (pas la clé privée d'Amazon). Pour que
    le jeu la confiance, elle est ajoutée aux bundles CA que le jeu lit
    (trust_root_in_bundles) — pas d'injection, jeu intact.
    """
    san = ",".join(f"DNS:{h}" for h in config.CERT_SANS)
    ext = os.path.join(config.DATA_DIR, "leaf.ext")
    csr = os.path.join(config.DATA_DIR, "leaf.csr")
    leaf = os.path.join(config.DATA_DIR, "leaf.pem")
    try:
        # 1) Racine CA auto-signée (CA:TRUE) — clé NON chiffrée (genrsa) pour
        #    éviter le prompt de passphrase à la relecture (-CAkey).
        if _run(["openssl", "genrsa", "-out", config.ROOT_KEY, "2048"],
                          capture_output=True, timeout=120).returncode != 0:
            return False
        if _run(
                ["openssl", "req", "-x509", "-new", "-key", config.ROOT_KEY,
                 "-out", config.ROOT_PEM, "-subj", f"/CN={config.CERT_CN}",
                 "-days", "3650",
                 "-addext", "basicConstraints=critical,CA:TRUE",
                 "-addext", "keyUsage=critical,keyCertSign,cRLSign"],
                capture_output=True, timeout=120).returncode != 0:
            return False
        if _run(["openssl", "x509", "-in", config.ROOT_PEM,
                           "-outform", "der", "-out", config.ROOT_CER],
                          capture_output=True, timeout=60).returncode != 0:
            return False
        # 2) Feuille : clé NON chiffrée + CSR, puis signature par la racine
        #    (SAN + serverAuth). Clés non chiffrées -> pas de prompt passphrase.
        if _run(["openssl", "genrsa", "-out", config.KEY_PEM, "2048"],
                          capture_output=True, timeout=120).returncode != 0:
            return False
        if _run(
                ["openssl", "req", "-new", "-key", config.KEY_PEM,
                 "-out", csr, "-subj", f"/CN={config.CERT_SANS[0]}"],
                capture_output=True, timeout=120).returncode != 0:
            return False
        with open(ext, "w", encoding="ascii") as f:
            f.write("basicConstraints=critical,CA:FALSE\n")
            f.write("keyUsage=critical,digitalSignature,keyEncipherment\n")
            f.write("extendedKeyUsage=serverAuth\n")
            f.write(f"subjectAltName={san}\n")
        if _run(
                ["openssl", "x509", "-req", "-in", csr,
                 "-CA", config.ROOT_PEM, "-CAkey", config.ROOT_KEY,
                 "-CAcreateserial", "-out", leaf, "-days", "825",
                 "-extfile", ext],
                capture_output=True, timeout=120).returncode != 0:
            return False
        # 3) cert.pem = chaîne complète présentée au client : feuille + notre
        #    racine + (si présent) le vrai Amazon Root CA 1. La racine Amazon
        #    matche la clé épinglée (PinnedPublicKeys) ; notre racine (en bundle)
        #    permet la vérification OpenSSL de la feuille. Les deuxcohabitent.
        amazon_root = os.path.join(config.DATA_DIR, "amazon_root_ca1.pem")
        parts = [leaf, config.ROOT_PEM]
        if os.path.exists(amazon_root):
            parts.append(amazon_root)
        with open(config.CERT_PEM, "w", encoding="ascii") as out:
            for p in parts:
                with open(p, "r", encoding="ascii") as f:
                    out.write(f.read())
        if _run(["openssl", "x509", "-in", config.CERT_PEM,
                           "-outform", "der", "-out", config.CERT_CER],
                          capture_output=True, timeout=60).returncode != 0:
            return False
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def trust_root_in_bundles():
    """Ajoute notre racine aux bundles CA que le jeu lit (meilleur effort).
    Retourne la liste des bundles non inscriptibles (chemins protégés -> il
    faut des droits admin). Idempotent : on n'ajoute pas deux fois la même racine.
    """
    if not os.path.exists(config.ROOT_PEM):
        return []
    root_pem = open(config.ROOT_PEM, "r", encoding="ascii").read()
    root_norm = root_pem.replace("\r\n", "\n").strip()
    need_admin = []
    for bundle in config.BUNDLE_FILES:
        if not os.path.exists(bundle):
            continue
        try:
            data = open(bundle, "r", encoding="ascii", errors="replace").read()
            # idempotence : le PEM de la racine (normalisé) est-il déjà dans le
            # bundle ? (le sujet CN est en base64, une comparaison de chaîne ne
            # marche pas -> on compare le PEM complet).
            if root_norm in data.replace("\r\n", "\n"):
                continue
            with open(bundle, "a", encoding="ascii") as f:
                f.write("\n" + root_pem)
        except (PermissionError, OSError):
            need_admin.append(bundle)
    return need_admin


def untrust_root_in_bundles():
    """Retire notre racine des bundles CA que le jeu lit (nettoyage à la sortie
    du cheat). Idempotent : ne fait rien si la racine n'y est pas. Retourne la
    liste des bundles modifiés. Un bundle protégé (C:\\Windows) peut exiger des
    droits admin -> ignoré silencieusement, comme côté ajout."""
    if not os.path.exists(config.ROOT_PEM):
        return []
    root_pem = open(config.ROOT_PEM, "r", encoding="ascii").read()
    root_norm = root_pem.replace("\r\n", "\n").strip()
    modified = []
    for bundle in config.BUNDLE_FILES:
        if not os.path.exists(bundle):
            continue
        try:
            data = open(bundle, "r", encoding="utf-8", errors="replace").read()
            norm = data.replace("\r\n", "\n")
            if root_norm not in norm:
                continue
            norm = norm.replace(root_norm, "")
            norm = re.sub(r"\n{2,}", "\n", norm)  # compacte les lignes vides
            with open(bundle, "w", encoding="utf-8") as f:
                f.write(norm)
            modified.append(bundle)
        except (PermissionError, OSError):
            pass
    return modified


def purge_all_cheat_roots():
    """Retire TOUTES les racines « DBD Unlocker » des magasins Root Windows
    (CurrentUser ET LocalMachine) — nettoyage à la sortie du cheat. Utilise
    certutil, car le Remove .NET peut être refusé par Windows. Idempotent :
    renvoie 0 si déjà propre. Retourne le nombre de suppressions vues."""
    cmds = [
        ["certutil", "-delstore", "-user", "Root", "DBD Unlocker Root"],
        ["certutil", "-delstore", "Root", "DBD Unlocker Root"],
    ]
    removed = 0
    for cmd in cmds:
        try:
            r = _run(cmd, capture_output=True, timeout=60)
            out = r.stdout.decode("utf-8", "replace")
            removed += out.count("Suppression du certificat")
        except (OSError, subprocess.SubprocessError):
            pass
    return removed


def remove_root_traces():
    """Nettoyage complet à la sortie du cheat : retire notre racine des bundles
    CA du jeu ET toutes les racines « DBD Unlocker » du magasin Root Windows.
    Appelé par finalize(). Idempotent. Retourne (bundles modifiés, nb racines
    retirées du magasin)."""
    bundles = untrust_root_in_bundles()
    n = purge_all_cheat_roots()
    return bundles, n


def ensure_cert():
    os.makedirs(config.DATA_DIR, exist_ok=True)
    if os.path.exists(config.CERT_PEM) and os.path.exists(config.KEY_PEM):
        print(f"[cert] réutilisation de {config.DATA_DIR}")
    else:
        print("[cert] génération d'un certificat auto-signé (RSA 2048)...")
        if _gen_cert_openssl_files():
            print("[cert] génération via openssl (compatible CNG)")
        else:
            print("[cert] openssl indisponible : génération pure Python")
            cert_der, pkcs1 = make_cert()
            with open(config.CERT_PEM, "wb") as f:
                f.write(_pem("CERTIFICATE", cert_der).encode("ascii"))
            with open(config.KEY_PEM, "wb") as f:
                f.write(_pem("RSA PRIVATE KEY", pkcs1).encode("ascii"))
            with open(config.CERT_CER, "wb") as f:
                f.write(cert_der)
    # Confiance Windows : on n'ajoute la racine au magasin Root UTILISATEUR que
    # si elle n'y est pas déjà (même empreinte SHA1). Pas de réinstallation ->
    # AUCUN dialogue « Voulez-vous installer ce certificat ? » à chaque lancement
    # (l'utilisateur n'est pas là pour cliquer). On purge aussi les vieilles
    # racines du même nom dont l'empreinte ne correspond plus à la racine courante.
    #
    # Pourquoi .NET et pas certutil : certutil vérifie la signature à l'ajout et
    # la rejette (« signature ne correspond pas à la clé publique », rc 0x8007000d)
    # même quand elle est mathématiquement valide. X509Store.Add (.NET) ajoute le
    # cert sans cette vérification -> la racine est dans le magasin que le jeu
    # peut consulter.
    if _root_trusted(config.ROOT_CER):
        _purge_stale_roots(config.ROOT_CER)
        print(f"[cert] racine «{config.CERT_CN}» déjà enracinée — rien à refaire.")
    elif _enroot_dotnet(config.ROOT_CER):
        print(f"[cert] racine «{config.CERT_CN}» enracinée (magasin utilisateur Root).")
    else:
        # secours : certutil (peut afficher un dialogue, rare)
        _run(["certutil", "-delstore", "-user", "Root", config.CERT_CN],
                       capture_output=True)
        _run(["certutil", "-addstore", "-user", "Root", config.ROOT_CER],
                       capture_output=True)
        print(f"[cert] racine «{config.CERT_CN}» enracinée via certutil.")
    # Confiance du jeu (OpenSSL) : ajout de la racine aux bundles CA du jeu.
    need_admin = trust_root_in_bundles()
    if need_admin:
        print(f"[cert] bundles CA à mettre à jour (admin requis) : {need_admin}")
    else:
        print("[cert] racine ajoutée aux bundles CA du jeu (si pas déjà présente).")


def _enroot_dotnet(cert_path):
    """Ajoute cert_path au magasin Root utilisateur via .NET (X509Store.Add),
    en supprimant d'abord les anciennes racines du même nom. Retourne True si OK.
    """
    ps = (
        f"$cer='{cert_path}';"
        "$ErrorActionPreference='Stop';"
        "$store=New-Object System.Security.Cryptography.X509Certificates.X509Store"
        "('Root','CurrentUser');"
        "$store.Open('ReadWrite');"
        "$olds=@($store.Certificates | Where-Object { $_.Subject -like '*DBD Unlocker*' });"
        "foreach($o in $olds){ $store.Remove($o) };"
        "$c=[System.Security.Cryptography.X509Certificates.X509Certificate2]::new($cer);"
        "$store.Add($c);"
        "$store.Close();"
    )
    try:
        r = _run(["powershell", "-NoProfile", "-Command", ps],
                           capture_output=True, timeout=60)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _root_trusted(cert_path):
    """True si un certificat de MÊME empreinte SHA1 que cert_path est déjà dans
    le magasin Root utilisateur. Alors on ne réinstalle pas -> pas de dialogue
    « Voulez-vous installer ce certificat ? » à chaque lancement. Lecture seule
    (aucun Remove/Add) donc aucun prompt Windows.
    """
    ps = (
        f"$cer='{cert_path}';"
        "$ErrorActionPreference='Stop';"
        "$c=[System.Security.Cryptography.X509Certificates.X509Certificate2]::new($cer);"
        "$th=$c.Thumbprint;"
        "$s=New-Object System.Security.Cryptography.X509Certificates.X509Store"
        "('Root','CurrentUser');"
        "$s.Open('ReadOnly');"
        "$n=@($s.Certificates | Where-Object { $_.Thumbprint -eq $th }).Count;"
        "$s.Close();"
        "Write-Output $n"
    )
    try:
        r = _run(["powershell", "-NoProfile", "-Command", ps],
                           capture_output=True, timeout=30)
        out = r.stdout.decode("ascii", "replace").strip()
        return out.isdigit() and int(out) > 0
    except (OSError, subprocess.SubprocessError):
        return False


def _purge_stale_roots(cert_path):
    """Retire du magasin Root utilisateur les racines « DBD Unlocker » dont
    l'empreinte SHA1 ne correspond PAS à la racine courante (cert_path). Les
    vieilles racines d'anciens certs empilent sinon le magasin. Remove
    programmatique (.NET) -> pas de dialogue Windows. Idempotent.
    """
    ps = (
        f"$cer='{cert_path}';"
        "$ErrorActionPreference='Stop';"
        "$c=[System.Security.Cryptography.X509Certificates.X509Certificate2]::new($cer);"
        "$th=$c.Thumbprint;"
        "$s=New-Object System.Security.Cryptography.X509Certificates.X509Store"
        "('Root','CurrentUser');"
        "$s.Open('ReadWrite');"
        "$olds=@($s.Certificates | Where-Object { $_.Subject -like '*DBD Unlocker*' "
        "-and $_.Thumbprint -ne $th });"
        "foreach($o in $olds){ $s.Remove($o) };"
        "$s.Close();"
    )
    try:
        _run(["powershell", "-NoProfile", "-Command", ps],
                       capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        pass