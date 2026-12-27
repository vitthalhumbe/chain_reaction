"""Exercise the installer with temporary SQLite, web roots and a simulated systemd."""
import shutil
import sqlite3
from contextlib import closing

import pytest

from deployment import install


@pytest.fixture
def server(tmp_path, monkeypatch):
    base = tmp_path / ".chainreaction"
    app = tmp_path / "chain_reaction"
    web = tmp_path / "www" / "chainreaction"
    sites = web.parent / "chainreaction-sites"
    for folder in [base / "backups", app, web, sites]:
        folder.mkdir(parents=True)
    (web / "index.html").write_text("original")
    (app / ".env").write_text("private")
    db = app / "chainreaction.db"
    with closing(sqlite3.connect(db)) as conn:
        conn.executescript("PRAGMA journal_mode=WAL; CREATE TABLE recovery_runs(status TEXT);")
    current = base / "current"
    current.symlink_to(app)
    for name, value in dict(BASE=base, APP=app, WEB=web, SITES=sites, CURRENT=current, DB=db).items():
        monkeypatch.setattr(install, name, value)
    calls = []
    monkeypatch.setattr(install, "service", calls.append)

    def move(command, options, source, destination):
        assert command == "mv"
        source.replace(destination)

    def fetch(domain, path):
        if path == "/api/v1/health":
            return b'{"status":"ok"}'
        return (web / (path[1:] or "index.html")).read_bytes()

    monkeypatch.setattr(install, "sudo", move)
    monkeypatch.setattr(install, "fetch", fetch)
    return calls


def staged(version):
    release = install.BASE / "releases" / version
    site = release / "site"
    (site / "assets").mkdir(parents=True)
    (site / "index.html").write_text(f'<script src="/assets/demo.js"></script>{version}')
    (site / "assets/demo.js").write_text(version)
    shutil.copytree(site, install.SITES / version)
    return release


def test_deploy_and_redeploy_preserve_wal_and_secrets(server):
    with closing(sqlite3.connect(install.DB)) as db:
        db.execute("INSERT INTO recovery_runs VALUES ('completed')")
        db.commit()
        for version in ["first", "second"]:
            release = staged(version)
            install.activate(release, "example.test")
            assert install.CURRENT.resolve() == release
            assert (install.WEB / "assets/demo.js").read_text() == version
            backup = install.BASE / "backups" / (version + ".sqlite3")
            assert backup.stat().st_mode & 0o777 == 0o600
            with closing(sqlite3.connect(backup)) as restored:
                assert restored.execute("SELECT * FROM recovery_runs").fetchall() == [("completed",)]
    assert (install.APP / ".env").read_text() == "private"
    assert server == ["stop", "start", "stop", "start"]


def test_deploy_refuses_active_run(server):
    with closing(sqlite3.connect(install.DB)) as db:
        db.execute("INSERT INTO recovery_runs VALUES ('running')")
        db.commit()
    with pytest.raises(RuntimeError, match="Recovery in progress"):
        install.activate(staged("busy"), "example.test")
    assert server == []


def test_failed_frontend_restores_both_releases(server):
    good = staged("good")
    install.activate(good, "example.test")
    bad = staged("bad")
    (install.SITES / "bad/assets/demo.js").write_text("stale")
    with pytest.raises(RuntimeError, match="Unexpected asset"):
        install.activate(bad, "example.test")
    assert install.CURRENT.resolve() == good
    assert install.WEB.resolve() == install.SITES / "good"
    assert server[-1] == "restart"


def test_backup_failure_keeps_previous_site(server, monkeypatch):
    def fail(*args):
        raise OSError("Disk full")
    monkeypatch.setattr(install, "backup", fail)
    with pytest.raises(OSError, match="Disk full"):
        install.activate(staged("no-space"), "example.test")
    assert server == ["stop", "restart"]
    assert install.CURRENT.resolve() == install.APP
    assert (install.WEB / "index.html").read_text() == "original"
