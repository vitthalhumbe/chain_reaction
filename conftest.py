# Root conftest.py — adds repo root to sys.path so pytest can import
# backend.simulation and schemas without installing the package.
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent))
