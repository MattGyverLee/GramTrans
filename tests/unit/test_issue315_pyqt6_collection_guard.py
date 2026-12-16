"""Issue #315: wizard tests must not install MagicMock PyQt6 stubs at import."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def test_ui_gating_and_wizard_page_flow_skip_before_stubbing_pyqt6():
    unit = Path(__file__).resolve().parent
    for name in (
        "test_ui_gating.py",
        "test_wizard_page_flow.py",
        "test_wizard_category_sync.py",
        "test_wizard_dry_run_hint.py",
    ):
        text = (unit / name).read_text(encoding="utf-8")
        assert "importlib.util.find_spec" in text, name
        assert "allow_module_level=True" in text, name
        skip_at = text.index("allow_module_level=True")
        setdefault_at = text.find('setdefault("PyQt6"')
        if setdefault_at != -1:
            assert skip_at < setdefault_at, (
                name + " must skip at import when PyQt6 is absent before stubbing"
            )


def test_wizard_modules_collect_when_pyqt6_import_blocked():
    """Collection must not ERROR when PyQt6 is unavailable (subprocess)."""
    repo = Path(__file__).resolve().parents[2]
    targets = [
        str(repo / "tests/unit/test_ui_gating.py"),
        str(repo / "tests/unit/test_wizard_page_flow.py"),
        str(repo / "tests/unit/test_wizard_category_sync.py"),
        str(repo / "tests/unit/test_wizard_dry_run_hint.py"),
    ]
    script = (
        "import importlib.util\n"
        "_real_find_spec = importlib.util.find_spec\n"
        "def _find_spec(name, package=None):\n"
        "    if name == 'PyQt6' or name.startswith('PyQt6.'):\n"
        "        return None\n"
        "    return _real_find_spec(name, package)\n"
        "importlib.util.find_spec = _find_spec\n"
        "import pytest\n"
        "code = pytest.main(['--collect-only', '-q', "
        + repr(targets)[1:-1]
        + "])\n"
        "assert code in (0, 5), 'collection aborted with exit %s' % (code,)\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(repo),
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr