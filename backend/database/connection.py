import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path


@contextmanager
def connect(path):
    with closing(sqlite3.connect(path)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            yield db


def initialize(path):
    with connect(path) as db:
        db.execute("PRAGMA journal_mode=WAL")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            db.executescript(Path(__file__).with_name("schema.sql").read_text())
            version = 1
        if version == 1:
            db.executescript(Path(__file__).with_name("auth_v2.sql").read_text())
            version = 2
        if version == 2:
            db.executescript(Path(__file__).with_name("recovery_v3.sql").read_text())
        elif version != 3:
            raise RuntimeError("Unsupported database version")
