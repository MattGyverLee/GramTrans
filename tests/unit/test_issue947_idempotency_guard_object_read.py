"""Issue #947: idempotency probe must not authorize Create on Object read failures."""
from __future__ import annotations

from gramtrans.Lib import transfer


SRC_GUID = "11111111-1111-1111-1111-111111111111"


class _RecordingSink:
    def __init__(self):
        self.warnings = []

    def Warning(self, msg):
        self.warnings.append(msg)

    def Info(self, msg):
        pass

    def Error(self, msg):
        pass


class _FakeTarget:
    def __init__(self, objects=None, *, probe_raises=False):
        self._objects = dict(objects or {})
        self._probe_raises = probe_raises
        self.asked = []

    def Object(self, guid):
        self.asked.append(guid)
        if self._probe_raises:
            raise RuntimeError("cache lookup exploded")
        return self._objects.get(guid)


def test_object_read_failure_skips_create_with_warning():
    target = _FakeTarget(probe_raises=True)
    sink = _RecordingSink()
    found, existing = transfer._idempotency_guard(
        target, SRC_GUID, "PartOfSpeech", sink,
    )
    assert (found, existing) == (True, None)
    assert target.asked == [SRC_GUID]
    assert len(sink.warnings) == 1
    assert "IDEMPOTENCY" in sink.warnings[0]
    assert "cache lookup exploded" in sink.warnings[0]


def test_absent_guid_exception_still_allows_create():
    class _AbsentRaises:
        asked = []

        def Object(self, guid):
            _AbsentRaises.asked.append(guid)
            raise Exception(f"Object not found: {guid}")

    sink = _RecordingSink()
    target = _AbsentRaises()
    found, existing = transfer._idempotency_guard(
        target, SRC_GUID, "PartOfSpeech", sink,
    )
    assert (found, existing) == (False, None)
    assert sink.warnings == []


def test_absent_guid_none_return_unchanged():
    target = _FakeTarget({})
    sink = _RecordingSink()
    found, existing = transfer._idempotency_guard(
        target, SRC_GUID, "PartOfSpeech", sink,
    )
    assert (found, existing) == (False, None)
    assert sink.warnings == []