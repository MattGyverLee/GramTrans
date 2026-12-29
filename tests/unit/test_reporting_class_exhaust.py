"""Class exhaust beyond #892-#910 slices: _safe/capture read failures
must reach dropped/exec_skips, not a debug log."""

from types import SimpleNamespace

from gramtrans.Lib import texts


def _ws_source(getter_ws=True):
    ws = SimpleNamespace(Id="en", Handle=1, IsVernacular=True)
    return SimpleNamespace(
        WritingSystems=SimpleNamespace(GetAll=lambda: [ws]))


def test_capture_per_ws_getter_failure_reports_once():
    dropped = []
    def boom(obj, handle):
        raise RuntimeError("getter refused")
    out = texts.capture_per_ws(
        boom, object(), _ws_source(), {}, frozenset({"en"}),
        owner_kind="Segment", owner_guid="seg-1", owner_label="",
        field_name="FreeTranslation", dropped=dropped)
    assert out == {}
    assert len(dropped) == 1
    assert "FreeTranslation" in dropped[0].reason
    assert "getter refused" in dropped[0].reason


def test_capture_per_ws_inventory_failure_reports():
    dropped = []
    source = SimpleNamespace(WritingSystems=SimpleNamespace(
        GetAll=lambda: (_ for _ in ()).throw(RuntimeError("ws refused"))))
    out = texts.capture_per_ws(
        lambda o, h: "x", object(), source, {}, frozenset(),
        owner_kind="WfiGloss", owner_guid="gl-1", owner_label="",
        field_name="Form", dropped=dropped)
    assert out == {}
    assert len(dropped) == 1
    assert "ws refused" in dropped[0].reason


def test_safe_on_error_invoked_and_value_none():
    seen = []
    assert texts._safe(lambda: 1 / 0, on_error=seen.append) is None
    assert len(seen) == 1 and isinstance(seen[0], ZeroDivisionError)
    assert texts._safe(lambda: 42, on_error=seen.append) == 42
    assert len(seen) == 1
