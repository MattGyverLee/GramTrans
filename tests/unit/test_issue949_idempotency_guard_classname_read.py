"""Issue #949: ClassName read failures must not masquerade as wrong-class skip."""

from unittest.mock import MagicMock

from gramtrans.Lib import transfer


class _FakeReportSink:
    def __init__(self):
        self.warnings = []

    def Warning(self, msg):  # noqa: N802
        self.warnings.append(msg)


def _target_with_object(obj, guid="aaaaaaaa-0000-0000-0000-000000000001"):
    target = MagicMock()
    target.Object.return_value = obj
    return target, guid


def test_classname_read_failure_reuses_when_interface_cast_succeeds(monkeypatch):
    guid = "aaaaaaaa-0000-0000-0000-000000000001"
    obj = MagicMock()
    type(obj).ClassName = property(lambda _s: (_ for _ in ()).throw(RuntimeError("COM")))
    monkeypatch.setitem(
        transfer._IDEMPOTENCY_CASTERS, "PartOfSpeech", lambda o: o)
    target, _ = _target_with_object(obj, guid)
    sink = _FakeReportSink()

    found, existing = transfer._idempotency_guard(
        target, guid, "PartOfSpeech", sink)

    assert found is True
    assert existing is obj
    assert len(sink.warnings) == 1
    assert "ClassName could not be read" in sink.warnings[0]
    assert "interface cast" in sink.warnings[0]
    assert "wrong" not in sink.warnings[0].lower()


def test_classname_read_failure_wrong_type_still_skips_without_reuse(monkeypatch):
    guid = "bbbbbbbb-0000-0000-0000-000000000002"
    obj = MagicMock()
    type(obj).ClassName = property(lambda _s: (_ for _ in ()).throw(RuntimeError("COM")))

    def _cast_raises_type(_o):
        raise TypeError("not a POS")

    monkeypatch.setitem(
        transfer._IDEMPOTENCY_CASTERS, "PartOfSpeech", _cast_raises_type)
    target, _ = _target_with_object(obj, guid)
    sink = _FakeReportSink()

    found, existing = transfer._idempotency_guard(
        target, guid, "PartOfSpeech", sink)

    assert found is True
    assert existing is None
    assert len(sink.warnings) == 1
    assert "exists as" in sink.warnings[0]
    assert "PartOfSpeech" in sink.warnings[0]


def test_classname_read_failure_cast_read_error_skips_create(monkeypatch):
    guid = "cccccccc-0000-0000-0000-000000000003"
    obj = MagicMock()
    type(obj).ClassName = property(lambda _s: (_ for _ in ()).throw(RuntimeError("COM")))

    def _cast_raises_os(_o):
        raise OSError("host down")

    monkeypatch.setitem(
        transfer._IDEMPOTENCY_CASTERS, "PartOfSpeech", _cast_raises_os)
    target, _ = _target_with_object(obj, guid)
    sink = _FakeReportSink()

    found, existing = transfer._idempotency_guard(
        target, guid, "PartOfSpeech", sink)

    assert found is True
    assert existing is None
    assert len(sink.warnings) == 1
    assert "could not be verified" in sink.warnings[0]