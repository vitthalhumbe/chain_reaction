"""Run as ubuntu on the existing ChainReaction EC2 host, from a staged release."""
import fcntl
import json
import os
import re
import shutil
import sqlite3
import subprocess
import time
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

HOME = Path.home()
BASE = HOME / ".chainreaction"
APP = HOME / "chain_reaction"
DB = APP / "chainreaction.db"
CURRENT = BASE / "current"
WEB = Path("/var/www/chainreaction")
SITES = WEB.parent / "chainreaction-sites"
DROPIN = Path("/etc/systemd/system/chainreaction.service.d/20-release.conf")
RELEASE = re.compile(r"\d{8}T\d{6}Z-[a-f0-9]+-\d+")


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def sudo(*args):
    run("sudo", "-n", *args)


def service(action):
    sudo("systemctl", action, "chainreaction.service")


def backup(source, destination):
    """Online SQLite backup includes committed WAL pages without copying sidecars."""
    partial = destination.with_suffix(".partial")
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("SELECT 1 FROM recovery_runs WHERE status IN ('queued','running')").fetchone():
            raise RuntimeError("Recovery in progress. Retry after it finishes.")
        with closing(sqlite3.connect(partial)) as copy:
            db.backup(copy)
            if copy.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("SQLite integrity check failed")
            if copy.execute("PRAGMA foreign_key_check").fetchone():
                raise RuntimeError("Invalid foreign keys in backup")
    partial.chmod(0o600)
    partial.replace(destination)


def prepare(release):
    service("is-active")
    sudo("nginx", "-t")
    if not DB.is_file() or not (APP / ".env").is_file() or not (WEB / "index.html").is_file():
        raise RuntimeError("Missing existing database, environment or public site")
    if shutil.disk_usage(BASE).free < DB.stat().st_size * 2 + 512 * 1024**2:
        raise RuntimeError("Insufficient free disk for deployment and backup")
    uv = HOME / ".local/bin/uv"
    run(uv, "venv", "--python", "3.13", release / ".venv")
    python = release / ".venv/bin/python"
    run(uv, "pip", "install", "--python", python, "-r", release / "backend/requirements.txt")
    (release / ".env").symlink_to(APP / ".env")
    # Validate agent initialization without making a Groq request. FastAPI lifespan (including migrations) runs after the backup.
    origin = subprocess.check_output([python, "-c",
        "from backend.main import app; s=app.state.settings; "
        "from backend.agents.graph import build_recovery_graph; "
        "from backend.agents.llm import build_llm; "
        "build_recovery_graph(llm=build_llm()); "
        "print(s.app_origin if s.production else '')"], cwd=release, text=True,
        env={**os.environ, "DATABASE_PATH": str(DB)}).strip()
    domain = urlsplit(origin).hostname
    if not domain or origin != f"https://{domain}":
        raise RuntimeError("Expected production HTTPS APP_ORIGIN")
    sudo("install", "-d", "-o", "ubuntu", "-g", "www-data", "-m", "755", SITES)
    site = SITES / release.name
    shutil.copytree(release / "site", site)
    for item in [site, *site.rglob("*")]:
        item.chmod(0o755 if item.is_dir() else 0o644)
    return domain


def configure_service():
    # Keep the original checkout intact. The first rollback points back to it.
    if not CURRENT.exists():
        CURRENT.symlink_to(APP)
    config = f"""[Service]
WorkingDirectory={CURRENT}
Environment=DATABASE_PATH={DB}
ExecStart=
ExecStart={CURRENT}/.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --workers 1
"""
    if not DROPIN.exists() or DROPIN.read_text() != config:
        source = BASE / "20-release.conf"
        source.write_text(config)
        sudo("install", "-D", "-m", "644", source, DROPIN)
        sudo("systemctl", "daemon-reload")


def switch_api(target):
    link = BASE / "current.next"
    link.unlink(missing_ok=True)
    link.symlink_to(target)
    link.replace(CURRENT)


def switch_site(target):
    link = SITES / "next"
    link.unlink(missing_ok=True)
    link.symlink_to(target)
    sudo("mv", "-Tf", link, WEB)


def fetch(domain, path):
    # Exercise the existing HTTPS virtual host, TLS certificate and Nginx proxy.
    return subprocess.check_output([
        "curl", "-fsS", "--max-time", "4", "--noproxy", "*",
        "--resolve", f"{domain}:443:127.0.0.1", f"https://{domain}{path}",
    ], stderr=subprocess.PIPE)


def healthy(domain):
    for _ in range(15):
        try:
            if json.loads(fetch(domain, "/api/v1/health")) == {"status": "ok"}:
                return
        except (subprocess.CalledProcessError, ValueError):
            pass
        time.sleep(1)
    raise RuntimeError("HTTPS API check failed. Inspect journalctl -u chainreaction")


def activate(release, domain):
    previous = CURRENT.resolve(strict=True)
    previous_site = WEB.resolve(strict=True) if WEB.is_symlink() else SITES / "original"
    if not WEB.is_symlink() and previous_site.exists():
        raise RuntimeError("Original web directory already saved. Inspect before retrying.")
    destination = BASE / "backups" / (release.name + ".sqlite3")
    print("Creating verified SQLite backup", destination, flush=True)
    # Check before stopping, then check again in backup to catch new submissions.
    with closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("SELECT 1 FROM recovery_runs WHERE status IN ('queued','running')").fetchone():
            raise RuntimeError("Recovery in progress. Retry after it finishes.")
    try:
        service("stop")
        backup(DB, destination)
        switch_api(release)
        service("start")
        healthy(domain)
        if not WEB.is_symlink():
            sudo("mv", "-T", WEB, previous_site)
        switch_site(SITES / release.name)
        if fetch(domain, "/") != (release / "site/index.html").read_bytes():
            raise RuntimeError("Unexpected homepage")
        for asset in re.findall(r'(?:src|href)="(/assets/[^"]+)"', (release / "site/index.html").read_text()):
            if fetch(domain, asset) != (release / "site" / asset[1:]).read_bytes():
                raise RuntimeError("Unexpected asset: " + asset)
    except BaseException:
        print("Rolling back code and web files. SQLite will not be overwritten.", flush=True)
        try:
            if WEB.is_symlink() or not WEB.exists():
                switch_site(previous_site)
        finally:
            switch_api(previous)
            service("restart")
            healthy(domain)
        raise
    (release / ".activated").touch()
    print(f"Verified https://{domain}/ and /api/v1/health", flush=True)
    return previous, previous_site


def main():
    os.umask(0o077)
    release = Path.cwd()
    if release.parent != BASE / "releases" or not RELEASE.fullmatch(release.name):
        raise RuntimeError("Unexpected release path")
    with (BASE / "deploy.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        (BASE / "backups").mkdir(exist_ok=True, mode=0o700)
        domain = prepare(release)
        configure_service()
        previous, previous_site = activate(release, domain)
        # Only remove older managed builds, never user files or future uploads.
        for entry in release.parent.iterdir():
            if (RELEASE.fullmatch(entry.name) and entry not in (release, previous)
                    and (entry / ".activated").is_file() and not entry.is_symlink()):
                site = SITES / entry.name
                if site.is_dir() and site != previous_site:
                    shutil.rmtree(site)
                shutil.rmtree(entry)
        backups = sorted((p for p in (BASE / "backups").glob("*.sqlite3")
                          if RELEASE.fullmatch(p.stem)), key=lambda p: p.stat().st_mtime_ns, reverse=True)
        for path in backups[7:]:
            path.unlink()


if __name__ == "__main__":
    main()
