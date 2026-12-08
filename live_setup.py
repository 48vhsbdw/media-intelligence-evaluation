import json
import os
import secrets
import subprocess
import sys
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from uuid import uuid4

import httpx
from psycopg import sql
from sqlalchemy.engine import make_url

REFERENCE = Path(__file__).resolve().parents[1] / "media-intelligence"


class Instance:
    def __init__(self, organization, port, database_url, directory):
        self.organization = organization
        self.port = port
        self.url = f"http://127.0.0.1:{port}"
        self.token = secrets.token_hex(32)
        self.directory = directory
        self.process = None
        self.env = {
            **os.environ,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": str(REFERENCE / "src"),
            "DATABASE_URL": database_url,
            "LOCAL_API_TOKEN": self.token,
            "ORGANIZATION_ID": organization,
            "DIRECTORY_FILE": str(directory),
        }
        self.client = httpx.Client(base_url=self.url, trust_env=False, timeout=15)

    def start(self):
        self.process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "media_intelligence.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(self.port),
                "--no-access-log",
            ],
            cwd=REFERENCE,
            env=self.env,
        )
        for _ in range(100):
            if self.process.poll() is not None:
                raise RuntimeError(f"{self.organization} exited during startup")
            try:
                if self.client.get("/health/ready").is_success:
                    return
            except httpx.ConnectError:
                pass
            time.sleep(0.1)
        raise TimeoutError(f"{self.organization} did not become ready")

    def stop(self):
        if self.process is not None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.process = None

    def request(self, method, path, body=None, *, expected=200, token=None):
        headers = {
            "Authorization": "Bearer " + (self.token if token is None else token)
        }
        response = self.client.request(method, path, json=body, headers=headers)
        assert response.status_code == expected, (
            method,
            path,
            response.status_code,
            response.text,
        )
        return response.json()

    def create(self, kind, fields, visibility="private"):
        return self.request(
            "POST",
            "/objects",
            {"type": kind, "data": fields, "visibility": visibility},
            expected=201,
        )

    def link(self, kind, source, target, visibility="public"):
        return self.create(
            "Relation",
            {
                "relation_type": kind,
                "source": {"id": source["id"]},
                "target": {"id": target["id"]},
            },
            visibility,
        )

    def issue_key(self, recipient):
        return self.request(
            "POST", "/subscribers", {"recipient": recipient}, expected=201
        )["key"]

    def subscribe(self, url, key):
        self.configure_subscriptions({"org-a": {"url": url, "key": key}})

    def configure_subscriptions(self, subscriptions):
        self.stop()
        self.directory.write_text(
            json.dumps({"subscriptions": subscriptions})
        )
        self.start()

    def pull(self, expected=200, *, provider="org-a"):
        return self.request("POST", f"/subscriptions/{provider}/pull", expected=expected)

    def history(self, obj):
        return self.request("GET", f"/objects/{obj['id']}/versions")["items"]


@contextmanager
def running_instance(admin, admin_url, organization, port, directory):
    # Pro Test und Organisation entsteht eine eigene Datenbank mit zufälligem Namen.
    name = "evaluation_" + uuid4().hex
    database = sql.Identifier(name)
    url = make_url(admin_url).set(drivername="postgresql+psycopg", database=name)
    admin.execute(sql.SQL("CREATE DATABASE {}").format(database))
    instance = Instance(
        organization, port, url.render_as_string(hide_password=False), directory
    )
    try:
        directory.write_text('{"subscriptions": {}}')
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=REFERENCE,
            env=instance.env,
            check=True,
        )
        instance.start()
        yield instance
    finally:
        instance.stop()
        instance.client.close()
        admin.execute(sql.SQL("DROP DATABASE {}").format(database))


@contextmanager
def controlled_provider(key):
    # Der Test legt fest, welches Paket der reguläre Abruf als Nächstes erhält.
    current = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if (
                self.path != "/exchange/public"
                or self.headers.get("Authorization") != "Bearer " + key
            ):
                self.send_error(403)
                return
            payload = json.dumps(current["package"]).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", current
        finally:
            server.shutdown()
            thread.join()
