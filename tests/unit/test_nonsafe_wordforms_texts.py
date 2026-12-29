"""Non-safe surface exhaust for Lib/wordforms.py + Lib/texts.py.

Principle: a failure (or absent ops surface with work pending) must reach
dropped/exec_skips -- never masquerade as parser-only / empty / already
done. GUID-identity-only segment loss stays log-only by design (033);
partial rebuild data loss reports.
"""
from types import SimpleNamespace

from gramtrans.Lib import texts, wordforms
from gramtrans.Lib.models import (
    AlignmentToken,
    AlignmentTokenKind,
    AnalysisPlan,
    EvalVerdict,
    GlossPlan,
    IdentityRef,
    MorphBundlePlan,
    ParagraphPlan,
    ProvisionedAgent,
    ReferenceAction,
    ReferenceDecision,
    SegmentPlan,
    TextTransferPlan,
)


def _boom(msg="refused"):
    def _raise(*_a, **_k):
        raise RuntimeError(msg)
    return _raise


# ---------------------------------------------------------------------------
# wordforms: agent provisioning
# ---------------------------------------------------------------------------

def test_plan_agent_read_failures_report_when_no_fallback():
    dropped = []
    target = SimpleNamespace(Agents=SimpleNamespace(
        GetHumanAgents=_boom("agents unreadable"),
        FindByType=_boom("find unreadable")))
    decision = wordforms.plan_agent(target, SimpleNamespace(), dropped=dropped)
    assert decision.created is True
    assert len(dropped) == 1
    assert dropped[0].field_name == "Agents"
    assert "agents unreadable" in dropped[0].reason


def test_plan_agent_fallback_success_reports_nothing():
    dropped = []
    agent = SimpleNamespace(guid="ag-1")
    target = SimpleNamespace(Agents=SimpleNamespace(
        GetHumanAgents=_boom(), FindByType=lambda _h: [agent]))
    decision = wordforms.plan_agent(target, SimpleNamespace(), dropped=dropped)
    assert decision.target_agent is agent
    assert dropped == []


def test_apply_agent_create_and_sethuman_failures_report():
    dropped = []
    target = SimpleNamespace(Agents=SimpleNamespace(Create=_boom("no create")))
    out = wordforms.apply_agent(
        ProvisionedAgent(target_agent=None, created=True), target,
        SimpleNamespace(), dropped=dropped)
    assert out is None
    assert len(dropped) == 1 and dropped[0].field_name == "Create"

    dropped = []
    agent = SimpleNamespace(guid="ag-2")
    target = SimpleNamespace(Agents=SimpleNamespace(
        Create=lambda _n: agent, SetHuman=_boom("not human")))
    out = wordforms.apply_agent(
        ProvisionedAgent(target_agent=None, created=True), target,
        SimpleNamespace(), dropped=dropped)
    assert out is agent
    assert len(dropped) == 1 and dropped[0].field_name == "Human"
    assert "not human" in dropped[0].reason


def test_apply_agent_absent_surface_reports():
    dropped = []
    out = wordforms.apply_agent(
        ProvisionedAgent(target_agent=None, created=True),
        SimpleNamespace(), SimpleNamespace(), dropped=dropped)
    assert out is None
    assert len(dropped) == 1 and "no Agents.Create" in dropped[0].reason


# ---------------------------------------------------------------------------
# wordforms: live human-evaluation reads
# ---------------------------------------------------------------------------

def test_live_human_evaluation_read_failure_is_not_parser_only(monkeypatch):
    dropped = []
    monkeypatch.setattr(wordforms, "_is_dotnet_object", lambda _o: True)
    analysis = SimpleNamespace(guid="an-1", Guid="an-1")
    assert wordforms._live_human_evaluation(
        analysis, dropped, SimpleNamespace()) is None
    assert len(dropped) == 1
    assert dropped[0].field_name == "HumanEvaluation"


def test_live_human_evaluation_icon_zero_is_parser_only_no_drop():
    dropped = []
    analysis = SimpleNamespace(guid="an-2", ApprovalStatusIcon=0)
    assert wordforms._live_human_evaluation(
        analysis, dropped, SimpleNamespace()) is None
    assert dropped == []


def test_live_gloss_human_evaluation_cast_failure_reports(monkeypatch):
    dropped = []
    monkeypatch.setattr(wordforms, "_is_dotnet_object", lambda _o: True)
    gloss = SimpleNamespace(guid="gl-1", Guid="gl-1")
    assert wordforms._live_gloss_human_evaluation(
        gloss, dropped, SimpleNamespace()) is None
    assert len(dropped) == 1
    assert dropped[0].owner_kind == "WfiGloss"


# ---------------------------------------------------------------------------
# wordforms: category resolution / apply
# ---------------------------------------------------------------------------

def test_resolve_category_decide_failure_reports(monkeypatch):
    dropped = []
    monkeypatch.setattr(wordforms._references, "decide_reference",
                        _boom("resolver refused"))
    category = SimpleNamespace(guid="pos-1", Guid="pos-1")
    analysis = SimpleNamespace(guid="an-3", Guid="an-3", CategoryRA=category)
    out = wordforms.resolve_or_report_category(
        analysis, object(), {}, dropped, ctx=SimpleNamespace())
    assert out is None
    assert len(dropped) == 1
    assert dropped[0].field_name == "CategoryRA"
    assert "resolver refused" in dropped[0].reason


def test_apply_category_target_none_reports_for_create_and_update():
    for action in (ReferenceAction.CREATE, ReferenceAction.UPDATE):
        dropped = []
        plan = AnalysisPlan(
            source_guid="an-4",
            category_decision=ReferenceDecision(
                action=action, target_item=None,
                source_item=SimpleNamespace(guid="pos-2", Guid="pos-2")))
        wordforms._apply_category(
            plan, object(), object(), object(), {}, None, {}, dropped,
            ctx=SimpleNamespace())
        assert len(dropped) == 1, action
        assert dropped[0].field_name == "CategoryRA"
        assert "no target item" in dropped[0].reason


# ---------------------------------------------------------------------------
# wordforms: absent ops surfaces with work pending
# ---------------------------------------------------------------------------

def test_apply_glosses_absent_surface_reports_per_gloss():
    dropped = []
    plan = AnalysisPlan(source_guid="an-5", glosses=(
        GlossPlan(source_guid="gl-2", forms={"en": "dog"}),
        GlossPlan(source_guid="gl-3", forms={"en": "cat"})))
    wordforms._apply_glosses(
        plan, SimpleNamespace(), object(), SimpleNamespace(), dropped)
    assert [d.owner_guid for d in dropped] == ["gl-2", "gl-3"]


def test_apply_analyses_absent_wordform_and_analysis_surfaces():
    plan = AnalysisPlan(source_guid="an-6", wordform_form={"en": "dog"},
                        wordform_guid="wf-1", verdict=EvalVerdict.HUMAN_APPROVED)
    # No Wordforms surface: wordform-None is reported once, at its cause.
    dropped = []
    wordforms.apply_analyses(
        [plan], None, SimpleNamespace(), SimpleNamespace(_ws_map={}),
        tag=object(), resolver_cache={}, dropped=dropped)
    assert len(dropped) == 1
    assert dropped[0].owner_kind == "WfiWordform"

    # Wordform resolves but no WfiAnalyses surface: analysis reported.
    dropped = []
    wf = SimpleNamespace(guid="wf-tgt")
    target = SimpleNamespace(Wordforms=SimpleNamespace(
        Find=lambda _f, _h: wf, Create=lambda *a, **k: wf))
    wordforms.apply_analyses(
        [plan], None, target, SimpleNamespace(_ws_map={}),
        tag=object(), resolver_cache={}, dropped=dropped)
    assert len(dropped) == 1
    assert dropped[0].owner_kind == "WfiAnalysis"
    assert "WfiAnalyses" in dropped[0].reason


def test_apply_spelling_absent_setter_reports_but_unplanned_is_silent():
    dropped = []
    plan = AnalysisPlan(source_guid="an-7", wordform_guid="wf-2",
                        spelling_status=1)
    wordforms._apply_spelling(
        plan, SimpleNamespace(), object(), dropped=dropped,
        ctx=SimpleNamespace())
    assert len(dropped) == 1 and dropped[0].field_name == "SpellingStatus"

    dropped = []
    wordforms._apply_spelling(
        AnalysisPlan(source_guid="an-7"), None, object(), dropped=dropped)
    assert dropped == []


def test_apply_morph_bundles_absent_surface_reports():
    dropped = []
    plans = [MorphBundlePlan(source_guid="mb-1", form={"en": "dog"})]
    wordforms.apply_morph_bundles(
        object(), plans, SimpleNamespace(), SimpleNamespace(), dropped)
    assert len(dropped) == 1 and dropped[0].owner_kind == "WfiMorphBundle"


def test_wire_ref_absent_setter_mirrors_exception_twin():
    dropped = []
    ref = IdentityRef(field_name="SenseRA", source_guid="sense-1",
                      target_obj=object(), resolved=True)
    plan = MorphBundlePlan(source_guid="mb-2", form={"en": "dog"})
    wordforms._wire_ref(SimpleNamespace(), "SetSense", object(), ref, plan,
                        dropped, SimpleNamespace())
    assert len(dropped) == 1
    assert dropped[0].field_name == "SenseRA"


def test_apply_alignment_without_analyses_rs_reports_every_token():
    dropped = []
    seg = SimpleNamespace(guid="seg-1", Guid="seg-1")
    tokens = [AlignmentToken(kind=AlignmentTokenKind.ANALYSIS,
                             source_guid="an-8"),
              AlignmentToken(kind=AlignmentTokenKind.PUNCTUATION,
                             source_guid="pun-1")]
    wordforms.apply_alignment(seg, tokens, SimpleNamespace(), dropped)
    assert [d.item_guid for d in dropped] == ["an-8", "pun-1"]
    assert all(d.field_name == "AnalysesRS" for d in dropped)


# ---------------------------------------------------------------------------
# texts: WS inventory helpers
# ---------------------------------------------------------------------------

def test_target_ws_ids_failure_reports_once_per_run_absent_fail_open():
    # Absent inventory surface: documented fail-open, not a failure.
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    assert texts.target_ws_ids(SimpleNamespace(), ctx=ctx) == frozenset()
    assert exec_skips == []

    # Present-but-broken inventory: reported, deduped per run.
    target = SimpleNamespace(WritingSystems=SimpleNamespace(
        GetAll=_boom("ws refused")))
    assert texts.target_ws_ids(target, ctx=ctx) == frozenset()
    assert texts.target_ws_ids(target, ctx=ctx) == frozenset()
    assert len(exec_skips) == 1
    assert "ws refused" in exec_skips[0].detail


def test_id_to_handle_failure_reports_absent_fail_open():
    dropped = []
    assert texts.id_to_handle(
        SimpleNamespace(), dropped=dropped, ctx=SimpleNamespace()) == {}
    assert dropped == []

    dropped = []
    project = SimpleNamespace(WritingSystems=SimpleNamespace(
        GetAll=_boom("handles refused")))
    assert texts.id_to_handle(
        project, dropped=dropped, ctx=SimpleNamespace()) == {}
    assert len(dropped) == 1 and "handles refused" in dropped[0].reason


def test_capture_per_ws_broken_inventory_reports_field():
    dropped = []
    source = SimpleNamespace(WritingSystems=SimpleNamespace())  # no GetAll
    out = texts.capture_per_ws(
        lambda _o, _h: "hello", object(), source, {},
        frozenset(), owner_kind="Segment", owner_guid="seg-2",
        owner_label="", field_name="FreeTranslation", dropped=dropped)
    assert out == {}
    assert len(dropped) == 1 and dropped[0].field_name == "FreeTranslation"


def test_capture_vernacular_default_ws_failure_reports_text_loss():
    dropped = []
    source = SimpleNamespace(
        GetDefaultVernacularWS=_boom("vern refused"),
        WritingSystems=SimpleNamespace(GetAll=_boom("inventory refused")))
    out = texts.capture_vernacular(
        "baseline", source, {}, frozenset(), owner_kind="Segment",
        owner_guid="seg-3", owner_label="", field_name="BaselineText",
        dropped=dropped)
    assert out == {}
    assert len(dropped) == 1
    assert "vern refused" in dropped[0].reason


def test_capture_vernacular_inventory_fallback_recovers_silently():
    dropped = []
    ws = SimpleNamespace(Id="vern", Handle=1, IsVernacular=True)
    source = SimpleNamespace(
        GetDefaultVernacularWS=_boom("vern refused"),
        WritingSystems=SimpleNamespace(GetAll=lambda: [ws]))
    out = texts.capture_vernacular(
        "baseline", source, {}, frozenset({"vern"}), owner_kind="Segment",
        owner_guid="seg-4", owner_label="", field_name="BaselineText",
        dropped=dropped)
    assert out == {"vern": "baseline"}
    assert dropped == []


# ---------------------------------------------------------------------------
# texts: absent surfaces in plan/apply
# ---------------------------------------------------------------------------

def test_source_text_tags_absent_surfaces_report():
    dropped = []
    text = SimpleNamespace(guid="t-1")  # no .tags, source has no GetContents
    assert texts._source_text_tags(
        SimpleNamespace(), text, dropped=dropped, ctx=SimpleNamespace(),
        text_guid="t-1") == []
    assert len(dropped) == 1 and dropped[0].field_name == "TagsOC"

    dropped = []
    source = SimpleNamespace(Texts=SimpleNamespace(
        GetContents=lambda _t: SimpleNamespace()))  # no TagsOC
    assert texts._source_text_tags(
        source, text, dropped=dropped, ctx=SimpleNamespace(),
        text_guid="t-1") == []
    assert len(dropped) == 1 and dropped[0].field_name == "TagsOC"


def test_text_disposition_absent_target_surface_reports():
    dropped = []
    action, guid = texts._text_disposition(
        SimpleNamespace(), "t-2", "Title", dropped=dropped,
        ctx=SimpleNamespace(), text_guid="t-2", text_label="Title")
    assert (action, guid) == (ReferenceAction.CREATE, None)
    assert len(dropped) == 1 and dropped[0].field_name == "TextsOC"


def test_plan_scalar_absent_getters_are_not_failed_reads():
    # GetSource has no flexicon wrapper live (compensated at apply);
    # an absent getter must not flood drops. Failed reads report (#516).
    dropped = []
    assert texts._plan_best_str(
        SimpleNamespace(), object(), "GetSource", field_name="Source",
        text_guid="t-3", text_label="", dropped=dropped,
        ctx=SimpleNamespace()) == ""
    assert texts._plan_is_translated(
        SimpleNamespace(), object(), text_guid="t-3", text_label="",
        dropped=dropped, ctx=SimpleNamespace()) is None
    assert dropped == []


def test_apply_texts_absent_texts_surface_reports_and_skips():
    dropped = []
    plan = TextTransferPlan(source_guid="t-4", title="Title")
    out = texts.apply_texts(
        [plan], None, SimpleNamespace(), SimpleNamespace(), tag=object(),
        report_sink=None, resolver_cache={}, dropped=dropped)
    assert len(dropped) == 1 and dropped[0].owner_guid == "t-4"
    assert len(out["skips"]) == 1 and out["added"] == 0


def test_write_segment_fields_absent_handle_reports():
    dropped = []
    seg_plan = SegmentPlan(
        source_guid="seg-5", free_translation={"en": "free"},
        literal_translation={"en": "lit"})
    seg_ops = SimpleNamespace(
        SetFreeTranslation=_boom("must not be called"),
        SetLiteralTranslation=_boom("must not be called"))
    texts._write_segment_fields(
        seg_plan, object(), seg_ops, object(), {}, {}, dropped=dropped,
        ctx=SimpleNamespace())
    assert [d.field_name for d in dropped] == [
        "FreeTranslation", "LiteralTranslation"]


def test_set_if_absent_setter_reports_value_loss():
    dropped = []
    texts._set_if(
        SimpleNamespace(), "SetAbbreviation", object(), "abbr",
        dropped=dropped, ctx=SimpleNamespace(), owner_guid="t-5",
        field_name="Abbreviation")
    assert len(dropped) == 1 and dropped[0].field_name == "Abbreviation"


# ---------------------------------------------------------------------------
# texts: segment rebuild partial failure + paragraph apply
# ---------------------------------------------------------------------------

class _AutoSeg:
    def __init__(self, guid, offset):
        self.guid = guid
        self.Guid = guid
        self.BeginOffset = offset


def _patch_rebuild_seams(monkeypatch, factory):
    monkeypatch.setattr(texts, "_segment_factory", lambda _t: factory)
    monkeypatch.setattr(texts, "_parse_dotnet_guid",
                        lambda g: ("GUID:" + g) if g else None)


def test_rebuild_partial_create_failure_reports_and_placeholds(monkeypatch):
    class _Factory:
        def __init__(self):
            self.calls = 0

        def Create(self, _owner, offset, _cache, guid):
            self.calls += 1
            if self.calls == 2:
                raise RuntimeError("factory boom")
            return _AutoSeg(guid, offset)

    _patch_rebuild_seams(monkeypatch, _Factory())
    auto = [_AutoSeg("auto-a", 0), _AutoSeg("auto-b", 12)]
    plans = [SegmentPlan(source_guid="src-1"), SegmentPlan(source_guid="src-2")]
    seg_ops = SimpleNamespace(Delete=lambda _s: None)
    dropped = []
    out = texts._rebuild_segments_with_source_guids(
        SimpleNamespace(Cache=object()), seg_ops, "PARA", plans, auto,
        "Text", dropped=dropped, ctx=SimpleNamespace())
    # Deleted segment is NOT spliced back; its slot is a None placeholder.
    assert out[0] is not None and out[1] is None
    assert len(dropped) == 1
    assert dropped[0].owner_guid == "src-2"
    assert "factory boom" in dropped[0].reason


def test_rebuild_partial_delete_failure_reports_deleted_prefix(monkeypatch):
    _patch_rebuild_seams(monkeypatch, SimpleNamespace(
        Create=lambda *_a: _AutoSeg("new", 0)))
    auto = [_AutoSeg("auto-a", 0), _AutoSeg("auto-b", 12)]
    plans = [SegmentPlan(source_guid="src-1"), SegmentPlan(source_guid="src-2")]
    deleted = []

    def _delete(seg):
        if deleted:
            raise RuntimeError("delete refused")
        deleted.append(seg)

    dropped = []
    out = texts._rebuild_segments_with_source_guids(
        SimpleNamespace(Cache=object()), SimpleNamespace(Delete=_delete),
        "PARA", plans, auto, "Text", dropped=dropped, ctx=SimpleNamespace())
    assert out[0] is None and out[1] is auto[1]
    assert len(dropped) == 1 and dropped[0].owner_guid == "src-1"


def test_rebuild_identity_only_loss_stays_log_only(monkeypatch):
    monkeypatch.setattr(texts, "_segment_factory", lambda _t: None)
    dropped = []
    out = texts._rebuild_segments_with_source_guids(
        SimpleNamespace(Cache=object()),
        SimpleNamespace(Delete=_boom("must not delete")), "PARA",
        [SegmentPlan(source_guid="src-1")], [_AutoSeg("auto-a", 0)],
        "Text", dropped=dropped, ctx=SimpleNamespace())
    assert out is None
    assert dropped == []


def test_apply_paragraphs_segment_read_failure_no_duplicates():
    plan = TextTransferPlan(
        source_guid="t-6", title="Title",
        paragraphs=(ParagraphPlan(
            source_guid="para-1",
            segments=(SegmentPlan(source_guid="seg-6",
                                  baseline={"vern": "hello"}),),
            baseline={"vern": "hello"}),))
    para_ops = SimpleNamespace(
        GetAll=lambda _t: [],
        Create=lambda *_a, **_k: SimpleNamespace(guid="para-tgt"))
    appended = []
    seg_ops = SimpleNamespace(
        GetAll=_boom("segments unreadable"),
        AppendSentence=lambda *a, **k: appended.append(a))
    dropped = []
    already, created = texts._apply_paragraphs(
        plan, object(), object(), para_ops, seg_ops, SimpleNamespace(),
        object(), {}, {"vern": 1}, 1, SimpleNamespace(),
        lambda *_a, **_k: None, {}, None, dropped)
    assert (already, created) == (False, 1)
    assert appended == []  # no duplicate sentences appended blind
    assert len(dropped) == 1
    assert dropped[0].field_name == "Segments"
    assert "segments unreadable" in dropped[0].reason


def test_apply_paragraphs_absent_ops_reports():
    plan = TextTransferPlan(
        source_guid="t-7", title="Title",
        paragraphs=(ParagraphPlan(source_guid="para-2"),))
    dropped = []
    out = texts._apply_paragraphs(
        plan, object(), object(), None, None, SimpleNamespace(), object(),
        {}, {}, 1, SimpleNamespace(), lambda *_a, **_k: None, {}, None,
        dropped)
    assert out == (False, 0)
    assert len(dropped) == 1 and dropped[0].owner_guid == "para-2"
