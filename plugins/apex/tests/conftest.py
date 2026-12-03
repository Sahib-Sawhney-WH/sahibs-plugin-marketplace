import shutil
import tempfile
from pathlib import Path
import pytest


@pytest.fixture
def temp_dir():
    d = Path(tempfile.mkdtemp(prefix="apex_plugin_test_"))
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)
