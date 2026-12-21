"""Issue #462 -- Preview entryref update plan must surface value-merge losses
on ``context._exec_skips`` when ``context._dropped`` is absent."""
from __future__ import annotations

import types

from gramtrans.Lib.categories import _plan_entryref_update_decisions
from gramtrans.Lib.models import GrammarCategory, SkipReason

from _fakes_entryref import ctx_create_and_wire, ref_record


class _RefNoSummary:
  def __init__(self, guid: str) -> None:
    self.guid = guid
    self.HideMinorEntry = 0


class _Entry:
  def __init__(self, guid: str, refs) -> None:
    self.guid = guid
    self.EntryRefsOS = refs


class _Target:
  def __init__(self, objs) -> None:
    self._objs = objs

  def get_object_by_guid(self, guid):
    return self._objs.get(guid)


def test_entryref_update_plan_reports_summary_loss_on_exec_skips() -> None:
  ref = _RefNoSummary("ref-1")
  target = _Target({"entry-1": _Entry("entry-1", refs=[ref])})
  rec = ref_record("ref-1", summary={"en": "text"})
  ctx = ctx_create_and_wire({"entry-1": [rec]})
  object.__setattr__(ctx, "_dropped", None)
  object.__setattr__(ctx, "_ws_map", None)
  object.__setattr__(ctx, "_closure_category", GrammarCategory.STEMS)
  exec_skips = []
  object.__setattr__(ctx, "_exec_skips", exec_skips)

  _plan_entryref_update_decisions(
      types.SimpleNamespace(guid="entry-1"), ctx, target)

  assert len(exec_skips) == 1
  skip = exec_skips[0]
  assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
  assert skip.category == GrammarCategory.STEMS
  assert "Summary" in skip.detail
  assert "unavailable" in skip.detail.lower()