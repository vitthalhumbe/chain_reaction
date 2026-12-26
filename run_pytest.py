import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import pytest

ret = pytest.main([
    "-v",
    "--tb=short",
    "tests/simulation",
])

with open("pytest_result.txt", "w", encoding="utf-8") as f:
    f.write(f"pytest exit code: {ret}\n")
    f.write("0=all passed, 1=some failed, 2=interrupted, 3=internal error, 4=usage error, 5=no tests\n")

sys.exit(ret)
