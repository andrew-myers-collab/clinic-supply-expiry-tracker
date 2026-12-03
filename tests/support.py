"""Shared helpers for the tests."""
import contextlib
import io
import os
import tempfile
from datetime import date

from clinicsupply import cli, db

TODAY = date(2026, 6, 1)


def new_db():
    return db.connect(":memory:")


def add(conn, name, expiry, qty=10, lot="", shelf="", received=None, cold=False, today=TODAY):
    return db.add_lot(conn, name, expiry, qty, today, lot=lot, shelf=shelf, cold=cold,
                      received=received)


def run(argv):
    """Run the CLI. Return (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


def temp_dir():
    return tempfile.TemporaryDirectory()


def write_file(folder, name, text):
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    return path
