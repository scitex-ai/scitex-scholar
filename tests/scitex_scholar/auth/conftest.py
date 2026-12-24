"""Receivers on 127.0.0.1 for the sign-in notices: a webhook and a mail server.

Nothing leaves the machine, and no setting of the user is read.
"""

import base64
import http.server
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import threading

import pytest

_PACKAGE = "scitex_notification"


@pytest.fixture
def environ():
    """The environment without any SciTeX setting; put back afterwards."""
    before = dict(os.environ)
    for name in [n for n in os.environ if n.startswith(("SCITEX_", "UNIMELB_"))]:
        if name != "SCITEX_DIR":
            del os.environ[name]
    yield os.environ
    os.environ.clear()
    os.environ.update(before)


@pytest.fixture
def said():
    """What the notices warned about. Each sentence is said once per process."""
    from scitex_scholar.auth import _notice

    before = set(_notice.SAID)
    _notice.SAID.clear()
    yield _notice.SAID
    _notice.SAID.clear()
    _notice.SAID.update(before)


@pytest.fixture
def without_package():
    """Python's own way to say "not installed": ``None`` in ``sys.modules``."""
    before = sys.modules.get(_PACKAGE)
    sys.modules[_PACKAGE] = None
    yield
    del sys.modules[_PACKAGE]
    if before is not None:
        sys.modules[_PACKAGE] = before


class _Listener(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.received.append(json.loads(body)["text"])
        self.send_response(self.server.status)
        self.end_headers()

    def log_message(self, *args):
        """Quiet."""


@pytest.fixture
def webhook(environ):
    """A local receiver for scitex-notification's ``webhook`` backend."""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Listener)
    server.received, server.status = [], 200
    threading.Thread(target=server.serve_forever, daemon=True).start()
    environ["SCITEX_NOTIFICATION_WEBHOOK_URL"] = (
        f"http://127.0.0.1:{server.server_port}/"
    )
    yield server
    server.shutdown()
    server.server_close()


class _MailServer:
    """A small real SMTP server (STARTTLS, AUTH) that keeps the mails it gets."""

    def __init__(self, cert, key):
        self.context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        self.context.load_cert_chain(cert, key)
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.port = self.listener.getsockname()[1]
        self.mails, self.logins = [], []
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                conn, _ = self.listener.accept()
            except OSError:
                return
            try:
                self._session(conn)
            except OSError:
                pass

    def _session(self, conn):
        conn.settimeout(10)
        stream = conn.makefile("rb")

        def reply(text):
            conn.sendall(text.encode() + b"\r\n")

        reply("220 localhost ESMTP")
        while True:
            line = stream.readline().decode().rstrip("\r\n")
            verb = line.split(" ", 1)[0].upper()
            if verb in ("EHLO", "HELO"):
                reply("250-localhost\r\n250-AUTH PLAIN\r\n250 STARTTLS")
            elif verb == "STARTTLS":
                reply("220 ready")
                conn = self.context.wrap_socket(conn, server_side=True)
                stream = conn.makefile("rb")
            elif verb == "AUTH":
                user = base64.b64decode(line.split()[2]).split(b"\0")[1]
                self.logins.append(user.decode())
                reply("235 ok")
            elif verb == "DATA":
                reply("354 go")
                data = b""
                while not data.endswith(b"\r\n.\r\n"):
                    data += stream.readline()
                self.mails.append(data[:-5].decode())
                reply("250 queued")
            elif verb == "QUIT" or not line:
                reply("221 bye")
                conn.close()
                return
            else:
                reply("250 ok")


@pytest.fixture
def mail_server(environ, tmp_path):
    """The local mail server, entered in scholar's own mail settings."""
    if shutil.which("openssl") is None:
        pytest.skip("openssl makes the certificate of the local mail server")
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1"]
        + ["-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1"]
        + ["-keyout", str(key), "-out", str(cert)],
        check=True,
        capture_output=True,
    )
    server = _MailServer(str(cert), str(key))
    environ.update(
        {
            "SCITEX_SCHOLAR_FROM_EMAIL_SMTP_CA_FILE": str(cert),
            "SCITEX_SCHOLAR_FROM_EMAIL_ADDRESS": "sender@example.org",
            "SCITEX_SCHOLAR_FROM_EMAIL_PASSWORD": "not-a-password",
            "SCITEX_SCHOLAR_FROM_EMAIL_SMTP_SERVER": "127.0.0.1",
            "SCITEX_SCHOLAR_FROM_EMAIL_SMTP_PORT": str(server.port),
            "SCITEX_SCHOLAR_NOTIFICATION_EMAIL": "reader@example.org",
        }
    )
    yield server
    server.listener.close()
