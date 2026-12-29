"""Read-failure-as-absent class (#922-#933): wordforms seams beyond slices."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms


def _boom(*_a, **_k):
    raise RuntimeError("read refused")


def test_resolve_by_guid_failure_reports_not_absent():
    dropped = []
    target = SimpleNamespace(get_object_by_guid=_boom)
    assert wordforms._resolve_by_guid(
        target, "g-1", dropped=dropped, ctx=SimpleNamespace()) is None
    assert len(dropped) == 1
    assert "could not be read" in dropped[0].reason


def test_resolve_by_guid_absent_is_silent():
    dropped = []
    target = SimpleNamespace(get_object_by_guid=lambda _g: None)
    assert wordforms._resolve_by_guid(
        target, "g-1", dropped=dropped, ctx=SimpleNamespace()) is None
    assert dropped == []


def test_find_failure_reports_then_creates():
    dropped = []
    created = SimpleNamespace(guid="wf-1")
    wf_ops = SimpleNamespace(Find=_boom, Create=lambda *_a, **_k: created)
    plan = SimpleNamespace(wordform_guid="wf-1", source_guid="an-1",
                           wordform_form={"en": "stem"})
    out = wordforms._find_or_create_wordform(
        plan, wf_ops, {}, {"en": 1}, dropped, ctx=SimpleNamespace())
    assert out is created
    assert len(dropped) == 1
    assert dropped[0].field_name == "Find"


def test_default_analysis_handle_failure_reports():
    dropped = []
    project = SimpleNamespace(GetDefaultAnalysisWSHandle=_boom)
    assert wordforms._default_analysis_handle(
        project, dropped, SimpleNamespace()) is None
    assert len(dropped) == 1


def test_seq_len_failure_reports():
    dropped = []

    class _Seq:
        @property
        def Count(self):
            raise RuntimeError("Count refused")

        def __len__(self):
            raise RuntimeError("len refused")

    assert wordforms._seq_len(_Seq(), dropped, SimpleNamespace(), "seg-1") == 0
    assert dropped  # at least the Count failure is reported
    assert all(d.field_name == "AnalysesRS" for d in dropped)
