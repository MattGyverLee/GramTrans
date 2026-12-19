"""Issue #466 -- Preview decide_reference losses reach exec_skips without drop collector."""
from __future__ import annotations

from gramtrans.Lib import categories, references
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    ReferenceAction,
    ReferenceCardinality,
    ReferenceFieldSpec,
    SkipReason,
)

WS_EN = 100


class _FakeTsString:
    def __init__(self, text):
        self.Text = text or None


class _FakeMultiString:
    def __init__(self, data=None):
        self._data = dict(data or {})

    def get_String(self, ws_handle):
        return _FakeTsString(self._data.get(ws_handle))


class _FakePossibility:
    def __init__(self, guid, name="", owner=None):
        self.Guid = guid
        self.guid = guid
        self.Name = _FakeMultiString({WS_EN: name} if name else {})
        self.Abbreviation = _FakeMultiString({})
        self.IsProtected = False
        self.Owner = owner
        self.OwningPossibility = owner

    @property
    def concrete(self):
        return self


class _FakeSense:
    def __init__(self, guid, sense_type=None):
        self.Guid = guid
        self.guid = guid
        self.ClassName = "LexSense"
        self.Gloss = _FakeMultiString({})
        self.SenseTypeRA = sense_type
        self.SensesOS = []
        self.ExamplesOS = []
        self.PicturesOS = []
        self.AppendixesRC = []
        self.ThesaurusItemsRC = []


class _FakeEntry:
    def __init__(self, guid, senses=()):
        self.Guid = guid
        self.guid = guid
        self.ClassName = "LexEntry"
        self.CitationForm = _FakeMultiString({})
        self.SensesOS = list(senses)
        self.EntryRefsOS = []
        self.LexemeFormOA = None
        self.AlternateFormsOS = []


def _ctx_with_exec_skips():
    exec_skips: list = []
    ctx = type(
        "Ctx",
        (),
        {
            "_exec_skips": exec_skips,
            "_closure_category": GrammarCategory.STEMS,
            "source_handle": object(),
            "target_handle": object(),
        },
    )()
    return ctx, exec_skips


def test_decide_reference_drop_appends_skip_when_only_exec_skips_wired():
  guid = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
  source_item = _FakePossibility(guid, name="missing-list")
  spec = ReferenceFieldSpec(
      owner_class="LexSense",
      field_name="SenseTypeRA",
      cardinality=ReferenceCardinality.ATOMIC,
      target_list_path=lambda target: None,
  )
  ctx, exec_skips = _ctx_with_exec_skips()

  decision = references.decide_reference(
      source_item, object(), spec, {}, dropped=None, context=ctx)

  assert decision is not None
  assert decision.action == ReferenceAction.REPORT_DROPPED
  assert len(exec_skips) == 1
  sk = exec_skips[0]
  assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
  assert "SenseTypeRA" in sk.detail
  assert "target list absent" in sk.detail


def test_decide_reference_still_appends_local_dropped():
  guid = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
  source_item = _FakePossibility(guid, name="missing-list")
  spec = ReferenceFieldSpec(
      owner_class="LexSense",
      field_name="SenseTypeRA",
      cardinality=ReferenceCardinality.ATOMIC,
      target_list_path=lambda target: None,
  )
  dropped: list = []

  references.decide_reference(
      source_item, object(), spec, {}, dropped=dropped, context=None)

  assert len(dropped) == 1
  assert dropped[0].item_guid == guid


def test_plan_entry_reference_decisions_routes_decide_drop_to_exec_skips(monkeypatch):
  sense_type = _FakePossibility(
      "cccccccc-cccc-cccc-cccc-cccccccccccc", name="orphan")
  sense = _FakeSense("sense-guid-466", sense_type=sense_type)
  entry = _FakeEntry("entry-guid-466", senses=[sense])
  ctx, exec_skips = _ctx_with_exec_skips()

  spec = ReferenceFieldSpec(
      owner_class="LexSense",
      field_name="SenseTypeRA",
      cardinality=ReferenceCardinality.ATOMIC,
      target_list_path=lambda target: None,
  )

  monkeypatch.setattr(
      references,
      "field_specs_for",
      lambda owner_class: (spec,) if owner_class == "LexSense" else (),
  )
  monkeypatch.setattr(
      categories,
      "_fill_custom_values",
      lambda *args, **kwargs: None,
  )
  monkeypatch.setattr(categories, "_report_dropped_entry_refs", lambda *a, **k: None)

  from gramtrans.Lib import owned
  monkeypatch.setattr(
      owned,
      "plan_owned_object_decisions",
      lambda *a, **k: (),
  )

  categories._plan_entry_reference_decisions(entry, ctx, target=object())

  assert len(exec_skips) == 1
  assert "SenseTypeRA" in exec_skips[0].detail