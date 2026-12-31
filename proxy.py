# proxy.py — Le proxy MITM local (interception + relais).
# Un seul rôle : intercepter les API bhvrdbd.com et relayer le reste.
import socket
import socketserver
import ssl
import threading

import config
import state
from audit import audit
from responses import route

_SERVER_CTX = None
_CLIENT_CTX = None
CACHE = {}


def server_context():
    """Contexte TLS serveur réutilisé (certificat chargé une seule fois)."""
    global _SERVER_CTX
    if _SERVER_CTX is None:
        _SERVER_CTX = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        _SERVER_CTX.load_cert_chain(config.CERT_PEM, config.KEY_PEM)
    return _SERVER_CTX


def client_context():
    """Contexte TLS client réutilisé (magasin système chargé une seule fois)."""
    global _CLIENT_CTX
    if _CLIENT_CTX is None:
        _CLIENT_CTX = ssl.create_default_context()
    return _CLIENT_CTX


class ProxyHandler(socketserver.BaseRequestHandler):
    def handle(self):
        conn = self.request
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = conn.recv(65536)
            if not chunk:
                return
            data += chunk
        head, _, _ = data.partition(b"\r\n\r\n")
        first = head.decode("latin-1").split("\r\n")[0].split()
        if len(first) < 2:
            return
        method, target = first[0], first[1]

        if method == "CONNECT":
            host, _, port = target.partition(":")
            port = int(port or 443)
            conn.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            if config.INTERCEPT_ALL or any(frag in host for frag in config.INTERCEPT_FRAGMENTS):
                state._log(f"[proxy] CONNECT intercepté : {host}:{port}")
                try:
                    tls = server_context().wrap_socket(conn, server_side=True)
                except Exception as exc:
                    state._log(f"[proxy] handshake TLS rejeté pour {host} : {exc}")
                    return
                self.serve_http(tls, host)
            else:
                state._log(f"[proxy] CONNECT tunnel : {host}:{port}")
                # Journal fichier des hôtes tunnelés (pour diagnostiquer la
                # décharge du modèle Strata quand le proxy système est activé).
                try:
                    with open(config.AUDIT_LOG, "a", encoding="utf-8") as f:
                        f.write(f"TUNNEL {host}:{port}\n")
                except OSError:
                    pass
                self.tunnel(conn, host, port)
        else:
            # requête en URI absolue (rare) : routage direct
            host = target.split("//", 1)[-1].split("/")[0]
            path = "/" + target.split("//", 1)[-1].split("/", 1)[1] \
                if "/" in target.split("//", 1)[-1] else "/"
            headers, body = self.read_headers_body(conn)
            result = route(path, body, CACHE)
            if result:
                send_response(conn, result[0], result[1])
                audit(method, path, "intercepté", result[0])
            else:
                status, sample = forward(conn, host, 443, method, path, headers, body)
                audit(method, path, "transféré", status, sample)

    # lecture des en-têtes + corps d'une requête HTTP
    def read_headers_body(self, sock):
        rf = sock.makefile("rb")
        headers = {}
        while True:
            line = rf.readline()
            if not line or line in (b"\r\n", b"\n"):
                break
            if b":" in line:
                k, v = line.decode("latin-1").split(":", 1)
                headers[k.strip().lower()] = v.strip()
        body = b""
        cl = headers.get("content-length")
        if cl:
            body = rf.read(int(cl))
        return headers, body

    def serve_http(self, tls, host):
        # Un seul makefile pour ligne + en-têtes + corps : un second reader
        # sur le même socket TLS se bloque (les en-têtes sont déjà tamponnés
        # par le premier), d'où le temps d'attente du client.
        rf = tls.makefile("rb")
        while True:
            line = rf.readline()
            if not line:
                break
            parts = line.decode("latin-1").strip().split()
            if len(parts) < 2:
                break
            method, path = parts[0], parts[1]
            headers = {}
            while True:
                hline = rf.readline()
                if not hline or hline in (b"\r\n", b"\n"):
                    break
                if b":" in hline:
                    k, v = hline.decode("latin-1").split(":", 1)
                    headers[k.strip().lower()] = v.strip()
            body = b""
            cl = headers.get("content-length")
            if cl:
                body = rf.read(int(cl))
            result = route(path, body, CACHE)
            if result:
                send_response(tls, result[0], result[1])
                audit(method, path, "intercepté", result[0])
            else:
                status, sample = forward(tls, host, 443, method, path, headers, body)
                audit(method, path, "transféré", status, sample)

    def tunnel(self, conn, host, port):
        up = socket.create_connection((host, port), timeout=30)
        # Timeout retiré après l'établissement : sinon toute connexion au repos
        # >30 s est tuée par socket.timeout (ex. connexion longue du modèle
        # Strata qui passe par ce proxy -> il « se décharge » au lancement du cheat).
        up.settimeout(None)
        conn.settimeout(None)

        # Compteur de directions actives : on ne tue les sockets que quand les
        # DEUX directions sont mortes (sinon une connexion longue du modèle qui
        # se brève d'un côté serait coupée des deux côtés -> décharge Strata).
        alive = [2]
        lock = threading.Lock()

        def pump(a, b):
            try:
                while True:
                    chunk = a.recv(65536)
                    if not chunk:
                        break
                    b.sendall(chunk)
            except OSError:
                pass
            finally:
                # Déconnecte seulement la direction qui meurt (half-close), pas
                # l'autre : l'autre direction peut encore finir son transfert.
                with lock:
                    alive[0] -= 1
                    both_dead = alive[0] <= 0
                try:
                    a.shutdown(socket.SHUT_WR)
                except OSError:
                    pass
                if both_dead:
                    for s in (a, b):
                        try:
                            s.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass

        t = threading.Thread(target=pump, args=(up, conn), daemon=True)
        t.start()
        pump(conn, up)
        # `pump` a déjà décompté sa direction dans son finally ; on ferme juste
        # le socket amont. Le socket client est refermé par la direction morte.
        try:
            up.close()
        except OSError:
            pass


def send_response(sock, status, payload):
    head = (f"HTTP/1.1 {status} OK\r\n"
            f"Content-Type: application/json\r\n"
            f"Content-Length: {len(payload)}\r\n"
            f"Connection: keep-alive\r\n\r\n").encode("latin-1")
    sock.sendall(head + payload)


def forward(sock, host, port, method, path, headers, body):
    """Transfert direct vers le vrai serveur (Connection: close simplifie le framing).
    Retourne (statut HTTP, échantillon de la réponse réelle, toujours capturé
    jusqu'à CAPTURE_RESPONSE_BYTES). L'échantillon n'est JOURNALISÉ que si
    config.CAPTURE_RESPONSES ; il sert aussi à la détection du ban."""
    req = f"{method} {path} HTTP/1.1\r\n"
    for k, v in headers.items():
        req += f"{k}: {v}\r\n"
    req += "Connection: close\r\n\r\n"
    up = socket.create_connection((host, port), timeout=30)
    up = client_context().wrap_socket(up, server_hostname=host)
    up.sendall(req.encode("latin-1") + body)
    status = "?"
    sample = b""
    first = True
    while True:
        chunk = up.recv(65536)
        if not chunk:
            break
        if first:
            first = False
            try:
                parts = chunk.split(b"\r\n", 1)[0].decode("latin-1").split()
                if len(parts) >= 2:
                    status = parts[1]
            except (ValueError, UnicodeDecodeError):
                pass
        if len(sample) < config.CAPTURE_RESPONSE_BYTES:
            sample += chunk[:config.CAPTURE_RESPONSE_BYTES - len(sample)]
        sock.sendall(chunk)
    up.close()
    return status, sample





class ThreadedProxy(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_proxy():
    server = ThreadedProxy((config.PROXY_HOST, config.PROXY_PORT), ProxyHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread