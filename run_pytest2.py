"""Run pytest and capture output entirely within Python, write to file."""
import sys
import os
import io

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest

# Capture stdout/stderr
old_stdout = sys.stdout
old_stderr = sys.stderr
buf = io.StringIO()
sys.stdout = buf
sys.stderr = buf

try:
    ret = pytest.main([
        "-v", "--tb=short", "--no-header",
        "tests/simulation",
    ])
finally:
    sys.stdout = old_stdout
    sys.stderr = old_stderr

captured = buf.getvalue()

with open("pytest_result.txt", "w", encoding="utf-8") as f:
    f.write(captured)
    f.write(f"\n\npytest exit code: {ret}\n")
    f.write("(0=all passed, 1=some failed, 2=interrupted, 4=usage error, 5=no tests)\n")

print("pytest done, exit code:", ret)
print(captured[-3000:] if len(captured) > 3000 else captured)
