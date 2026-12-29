"""Issue #922: texts.py read failures must not pass as absent/blank.

A failed read that is silently treated as "nothing there" loses data
without a trace: an untitled text is duplicated because its fingerprint
could not be read, a text Source is never copied, an UPDATE target is
re-created, a paragraph lands under a regenerated GUID. Each failure
must reach dropped/exec_skips exactly once, with control flow and
defaults preserved (blank stays blank, fallthroughs still fall through).
"""

import sys
import types
from types import SimpleNamespace

from gramtrans.Lib import texts
from gramtrans.Lib.models import GrammarCategory, ReferenceAction, TextTransferPlan


def _ctx():
    exec_skips = []
    return SimpleNamespace(_exec_skips=exec_skips), exec_skips


# ---------------------------------------------------------------------------
# _text_fingerprint: read failure != blank
# ---------------------------------------------------------------------------

def _fingerprint_project(*, baseline="ká", baseline_exc=None,
                         para_text="", para_exc=None, paras_exc=None,
                         segs_exc=None):
    para, seg = object(), object()

    def get_paras(text):
        if paras_exc is not None:
            raise paras_exc
        return [para]

    def get_text(p):
        if para_exc is not None:
            raise para_exc
        return para_text

    def get_segs(p):
        if segs_exc is not None:
            raise segs_exc
        return [seg]

    def get_baseline(s):
        if baseline_exc is not None:
            raise baseline_exc
        return baseline

    return SimpleNamespace(
        Paragraphs=SimpleNamespace(GetAll=get_paras, GetText=get_text),
        Segments=SimpleNamespace(GetAll=get_segs, GetBaselineText=get_baseline),
    )


def test_fingerprint_baseline_read_failure_reports_not_blank():
    ctx, exec_skips = _ctx()
    project = _fingerprint_project(
        baseline_exc=RuntimeError("baseline exploded"))

    fp = texts._text_fingerprint(
        project, object(), dropped=None, ctx=ctx, side="source",
        text_guid="text-1")

    assert fp is None  # default preserved: no fingerprint
    assert len(exec_skips) == 1
    assert exec_skips[0].category is GrammarCategory.TEXTS
    assert "BaselineText" in exec_skips[0].detail
    assert "may be duplicated" in exec_skips[0].detail
    assert "RuntimeError" in exec_skips[0].detail


def test_fingerprint_blank_text_is_not_a_failure():
    ctx, exec_skips = _ctx()
    project = _fingerprint_project(baseline="  ", para_text="")

    fp = texts._text_fingerprint(
        project, object(), dropped=None, ctx=ctx, side="source",
        text_guid="text-1")

    assert fp is None
    assert exec_skips == []


def test_fingerprint_paragraphs_read_failure_reports():
    dropped = []
    project = _fingerprint_project(paras_exc=ValueError("no paras"))

    fp = texts._text_fingerprint(
        project, object(), dropped=dropped, side="target",
        text_guid="text-2")

    assert fp is None
    assert len(dropped) == 1
    assert dropped[0].field_name == "Paragraphs"
    assert dropped[0].owner_guid == "text-2"


def test_fingerprint_failure_reports_once_per_run():
    ctx, exec_skips = _ctx()
    project = _fingerprint_project(
        baseline_exc=RuntimeError("baseline exploded"))

    for guid in ("text-1", "text-2"):
        texts._text_fingerprint(
            project, object(), dropped=None, ctx=ctx, side="source",
            text_guid=guid)

    assert len(exec_skips) == 1


def test_text_disposition_threads_sink_into_fingerprint():
    ctx, exec_skips = _ctx()
    source = _fingerprint_project(
        baseline_exc=RuntimeError("baseline exploded"))
    target = SimpleNamespace(Texts=SimpleNamespace(GetAll=lambda: []))

    action, tgt = texts._text_disposition(
        target, "src-guid", "", source=source, source_text=object(),
        all_targets=[], dropped=None, ctx=ctx,
        text_guid="src-guid", text_label="")

    assert action == ReferenceAction.CREATE  # fallthrough preserved
    assert tgt is None
    assert len(exec_skips) == 1
    assert "fingerprint" in exec_skips[0].detail


# ---------------------------------------------------------------------------
# _copy_text_source: unresolved source text is a dropped Source field
# ---------------------------------------------------------------------------

def _install_fake_sil(monkeypatch, *, get_object=None, guid_parse=None):
    class _IdentityCast:
        def __new__(cls, obj):
            return obj

    fake_lcm = types.ModuleType("SIL.LCModel")
    fake_lcm.ICmObjectRepository = _IdentityCast
    fake_lcm.IText = _IdentityCast
    fake_lcm.IStTxtParaFactory = _IdentityCast
    fake_lcm.ITextTag = _IdentityCast

    fake_system = types.ModuleType("System")

    class _Guid:
        @staticmethod
        def Parse(value):
            if guid_parse is not None:
                return guid_parse(value)
            return value

    fake_system.Guid = _Guid

    monkeypatch.setitem(sys.modules, "SIL", types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setitem(sys.modules, "System", fake_system)
    return fake_lcm


def test_copy_text_source_getobject_failure_reports_drop(monkeypatch):
    _install_fake_sil(monkeypatch)

    def get_object(guid):
        raise KeyError(f"no such object {guid}")

    source = SimpleNamespace(
        ObjectRepository=lambda repo_type: SimpleNamespace(
            GetObject=get_object))
    plan = SimpleNamespace(source_guid="text-1", title="Story")
    dropped = []
    ctx = SimpleNamespace(_exec_skips=None)

    texts._copy_text_source(
        plan, source, object(), object(), {}, dropped, ctx)

    assert len(dropped) == 1
    assert dropped[0].owner_kind == "Text"
    assert dropped[0].owner_guid == "text-1"
    assert dropped[0].field_name == "Source"
    assert "could not be resolved" in dropped[0].reason
    assert "KeyError" in dropped[0].reason


def test_copy_text_source_absent_repository_surface_is_not_a_failure():
    dropped = []
    plan = SimpleNamespace(source_guid="text-1", title="Story")

    texts._copy_text_source(
        plan, SimpleNamespace(), object(), object(), {}, dropped,
        SimpleNamespace(_exec_skips=None))

    assert dropped == []


# ---------------------------------------------------------------------------
# _resolve_or_create_text_ex: GetAll / Find failures report, then fall through
# ---------------------------------------------------------------------------

class _ResolveOps:
    def __init__(self, *, getall_exc=None, find_exc=None):
        self.getall_exc = getall_exc
        self.find_exc = find_exc
        self.created = []

    def GetAll(self):
        if self.getall_exc is not None:
            raise self.getall_exc
        return []

    def Find(self, name):
        if self.find_exc is not None:
            raise self.find_exc
        return None

    def Create(self, name, genre, guid=None, contents_guid=None):
        obj = SimpleNamespace(name=name, guid=guid)
        self.created.append(obj)
        return obj


def _plan(*, disposition=ReferenceAction.CREATE, target_guid=None):
    return TextTransferPlan(
        source_guid="text-1", title="Story", disposition=disposition,
        paragraphs=(), target_guid=target_guid)


def test_resolve_or_create_getall_failure_reports_and_falls_through():
    ops = _ResolveOps(getall_exc=RuntimeError("inventory exploded"))
    dropped = []

    result, created = texts._resolve_or_create_text_ex(
        _plan(disposition=ReferenceAction.UPDATE, target_guid="text-1"),
        ops, {}, {}, dropped, SimpleNamespace(_exec_skips=None))

    assert created is True  # fallthrough preserved
    assert result is ops.created[0]
    assert len(dropped) == 1
    assert dropped[0].field_name == "TextsOC"
    assert "may be duplicated" in dropped[0].reason
    assert "RuntimeError" in dropped[0].reason


def test_resolve_or_create_find_failure_reports_and_falls_through():
    ops = _ResolveOps(find_exc=ValueError("find exploded"))
    ctx, exec_skips = _ctx()

    result, created = texts._resolve_or_create_text_ex(
        _plan(), ops, {}, {}, None, ctx)

    assert created is True
    assert result is ops.created[0]
    assert len(exec_skips) == 1
    assert "Find" in exec_skips[0].detail
    assert "lookup by title failed" in exec_skips[0].detail


# ---------------------------------------------------------------------------
# _default_vern_handle: broken getter reports once per run
# ---------------------------------------------------------------------------

def test_default_vern_handle_failure_reports_once():
    ctx, exec_skips = _ctx()

    def boom():
        raise RuntimeError("no vernacular WS")

    project = SimpleNamespace(GetDefaultVernacularWSHandle=boom)

    assert texts._default_vern_handle(project, dropped=None, ctx=ctx) is None
    assert texts._default_vern_handle(project, dropped=None, ctx=ctx) is None
    assert len(exec_skips) == 1
    assert "DefaultVernacularWSHandle" in exec_skips[0].detail


def test_default_vern_handle_absent_getter_is_not_a_failure():
    ctx, exec_skips = _ctx()
    assert texts._default_vern_handle(
        SimpleNamespace(), dropped=None, ctx=ctx) is None
    assert exec_skips == []


# ---------------------------------------------------------------------------
# _raw_create_paragraph: unparseable GUID -> identity loss in _failure_out
# ---------------------------------------------------------------------------

def test_raw_create_paragraph_guid_parse_failure_in_failure_out(monkeypatch):
    def bad_parse(value):
        raise ValueError(f"bad guid {value}")

    _install_fake_sil(monkeypatch, guid_parse=bad_parse)
    fake_text_ns = types.ModuleType("SIL.LCModel.Core.Text")
    fake_text_ns.TsStringUtils = SimpleNamespace(
        MakeString=lambda s, ws: SimpleNamespace(text=s, ws=ws))
    monkeypatch.setitem(sys.modules, "SIL.LCModel.Core.Text", fake_text_ns)

    created_with = []

    class _Para:
        Contents = None

    class _Factory:
        def Create(self, *args):
            created_with.append(args)
            return _Para()

    class _ParagraphsOS(list):
        def Add(self, obj):
            self.append(obj)

    target_text = SimpleNamespace(
        ContentsOA=SimpleNamespace(ParagraphsOS=_ParagraphsOS()))
    target = SimpleNamespace(GetFactory=lambda iface: _Factory())
    failures = []

    para = texts._raw_create_paragraph(
        target, target_text, "ká ", ws_handle=1, guid="not-a-guid",
        _failure_out=failures)

    assert para is not None  # paragraph still lands, under a new GUID
    assert created_with == [()]  # factory.Create() with no GUID
    assert len(failures) == 1
    assert "not-a-guid" in failures[0]
    assert "source identity was lost" in failures[0]
    assert "ValueError" in failures[0]


# ---------------------------------------------------------------------------
# _tags_by_begin_segment: cast fallback + read-failure reporting
# ---------------------------------------------------------------------------

class _RaisingTag:
    guid = "tag-1"

    @property
    def TagRA(self):
        raise RuntimeError("TagRA exploded")


def test_tags_by_begin_segment_tagra_read_failure_reports():
    dropped = []
    text = SimpleNamespace(tags=[_RaisingTag()])

    out = texts._tags_by_begin_segment(
        object(), text, dropped=dropped,
        ctx=SimpleNamespace(_exec_skips=None),
        text_guid="text-1", text_label="Story")

    assert out == {}
    assert len(dropped) == 1
    assert dropped[0].owner_kind == "TextTag"
    assert dropped[0].field_name == "TagRA"
    assert "was not reproduced" in dropped[0].reason


def test_tags_by_begin_segment_unset_tagra_is_not_a_failure():
    dropped = []
    tag = SimpleNamespace(guid="tag-1", TagRA=None, BeginSegmentRA=None)
    text = SimpleNamespace(tags=[tag])

    out = texts._tags_by_begin_segment(
        object(), text, dropped=dropped,
        ctx=SimpleNamespace(_exec_skips=None), text_guid="text-1")

    assert out == {}
    assert dropped == []


def test_tags_by_begin_segment_casts_proxy_hidden_tagra(monkeypatch):
    # A base-interface proxy hides TagRA/BeginSegmentRA (getattr -> None);
    # the ITextTag cast must recover them instead of skipping the tag.
    poss = SimpleNamespace(guid="poss-1")
    seg = SimpleNamespace(guid="seg-1")
    cast_view = SimpleNamespace(TagRA=poss, BeginSegmentRA=seg)

    fake_lcm = _install_fake_sil(monkeypatch)
    fake_lcm.ITextTag = lambda obj: cast_view
    monkeypatch.setattr(texts, "_is_dotnet_object", lambda obj: True)

    tag = SimpleNamespace(guid="tag-1", TagRA=None, BeginSegmentRA=None)
    text = SimpleNamespace(tags=[tag])
    dropped = []

    out = texts._tags_by_begin_segment(
        object(), text, dropped=dropped,
        ctx=SimpleNamespace(_exec_skips=None), text_guid="text-1")

    assert out == {"seg-1": [tag]}
    assert dropped == []
