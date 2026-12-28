"""Issue #841: sense-list RC Add must read-back before treating the link as written."""

from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, SkipReason

WS_EN = 100


class _FakeMultiString:
    def __init__(self, data: dict | None = None) -> None:
        self._data = dict(data or {})


class _NoOpColl:
  """LCM-style silent Add no-op."""

  def __init__(self) -> None:
      self._items: list = []

  def Add(self, item):  # noqa: ARG002
      return None

  def __iter__(self):
      return iter(self._items)


class _FakeColl:
    def __init__(self, items=(), fail: Exception | None = None):
        self._items = list(items)
        self._fail = fail

    def Add(self, item):
        if self._fail is not None:
            raise self._fail
        self._items.append(item)

    def __iter__(self):
        return iter(self._items)


class _FakeAppendix:
    def __init__(self, guid: str) -> None:
        self.Guid = guid
        self.guid = guid


class _FakeTarget:
    def __init__(self, appendixes=()):
        self.appendixes = list(appendixes)


class _FakeSourceSense:
    def __init__(self, guid: str, appendixes=()) -> None:
        self.Guid = guid
        self.guid = guid
        self.ClassName = "LexSense"
        self.Gloss = _FakeMultiString({WS_EN: "gloss"})
        self.AppendixesRC = list(appendixes)


def test_silent_appendix_add_reports_write_failed_drop():
    tgt_ap = _FakeAppendix("ap-g")
    target = _FakeTarget(appendixes=[tgt_ap])
    sense = _FakeSourceSense("s-g", appendixes=[_FakeAppendix("ap-g")])
    new_sense = type("Sense", (), {"AppendixesRC": _NoOpColl()})()
    dropped: list = []
    categories._resolve_sense_appendixes(sense, new_sense, target, dropped)
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "AppendixesRC"
    assert "WRITE_FAILED" in rec.reason
    assert "read-back" in rec.reason


def test_silent_appendix_add_sinks_to_exec_skips():
    tgt_ap = _FakeAppendix("ap-g")
    target = _FakeTarget(appendixes=[tgt_ap])
    sense = _FakeSourceSense("s-2", appendixes=[_FakeAppendix("ap-g")])
    new_sense = type("Sense", (), {"AppendixesRC": _NoOpColl()})()
    exec_skips = []
    ctx = type("Ctx", (), {"_exec_skips": exec_skips})()
    categories._resolve_sense_appendixes(sense, new_sense, target, None, context=ctx)
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.STEMS
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "AppendixesRC" in sk.detail
    assert "WRITE_FAILED" in sk.detail


def test_raising_add_still_reports_drop():
    # R6: the bespoke _try_add_sense_list_member helper was folded into
    # verified_write.verified_add; exercise the same path end-to-end.
    tgt_ap = _FakeAppendix("ap-x")
    target = _FakeTarget(appendixes=[tgt_ap])
    sense = _FakeSourceSense("s-g", appendixes=[_FakeAppendix("ap-x")])
    new_sense = type("Sense", (), {
        "AppendixesRC": _FakeColl(fail=RuntimeError("boom"))})()
    dropped: list = []
    categories._resolve_sense_appendixes(sense, new_sense, target, dropped)
    assert len(dropped) == 1
    assert "could not be added" in dropped[0].reason
    assert "RuntimeError" in dropped[0].reason