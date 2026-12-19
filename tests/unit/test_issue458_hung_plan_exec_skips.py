"""Issue #458: Preview hung-data plan legs reach exec_skips when dropped is unwired."""
from types import SimpleNamespace

from gramtrans.Lib import owned
from gramtrans.Lib.models import GrammarCategory, SkipReason


def _ctx_with_exec_skips(*, envs=(), stem_names=()):
    exec_skips: list = []
    pos = SimpleNamespace(
        guid="pos-1",
        Guid="pos-1",
        StemNamesOC=list(stem_names),
    )
    lang = SimpleNamespace(
        PhonologicalDataOA=SimpleNamespace(EnvironmentsOS=list(envs)),
        MorphologicalDataOA=SimpleNamespace(
            AdhocCoProhibitionsOC=SimpleNamespace(Add=lambda _o: None)),
    )
    ctx = SimpleNamespace(
        target_handle=SimpleNamespace(Cache=SimpleNamespace(LangProject=lang)),
        source_handle=SimpleNamespace(),
        _exec_skips=exec_skips,
    )
    return ctx, exec_skips


def test_plan_phone_env_missing_reaches_exec_skips():
    missing = SimpleNamespace(guid="env-missing", Guid="env-missing")
    src_allo = SimpleNamespace(
        guid="allo-1", Guid="allo-1", ClassName="MoStemAllomorph",
        PhoneEnvRC=[missing], StemNameRA=None)
    ctx, exec_skips = _ctx_with_exec_skips()

    owned._plan_phone_env_rc_decisions(src_allo, ctx, None)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.category == GrammarCategory.PH_ENVIRONMENT
    assert sk.source_guid == "allo-1"
    assert "PhoneEnvRC" in sk.detail


def test_plan_phone_env_still_appends_local_dropped():
    missing = SimpleNamespace(guid="env-missing", Guid="env-missing")
    src_allo = SimpleNamespace(
        guid="allo-1", Guid="allo-1", ClassName="MoStemAllomorph",
        PhoneEnvRC=[missing], StemNameRA=None)
    dropped: list = []
    lang = SimpleNamespace(
        PhonologicalDataOA=SimpleNamespace(EnvironmentsOS=[]),
        MorphologicalDataOA=SimpleNamespace(
            AdhocCoProhibitionsOC=SimpleNamespace(Add=lambda _o: None)),
    )
    ctx = SimpleNamespace(
        target_handle=SimpleNamespace(Cache=SimpleNamespace(LangProject=lang)),
        source_handle=None,
    )

    owned._plan_phone_env_rc_decisions(src_allo, ctx, dropped)

    assert len(dropped) == 1
    assert dropped[0].field_name == "PhoneEnvRC"
    assert len(getattr(ctx, "_exec_skips", [])) == 0


def test_plan_stem_name_unresolved_reaches_exec_skips():
    stem = SimpleNamespace(guid="sn-1", Guid="sn-1", Owner=SimpleNamespace(
        guid="pos-absent", Guid="pos-absent"))
    src_allo = SimpleNamespace(
        guid="allo-sn", Guid="allo-sn", ClassName="MoStemAllomorph",
        PhoneEnvRC=[], StemNameRA=stem)
    ctx, exec_skips = _ctx_with_exec_skips()

    owned._plan_stem_name_ra_decision(src_allo, ctx, None)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.category == GrammarCategory.AFFIXES
    assert "StemNameRA" in sk.detail


def test_plan_apr_missing_member_reaches_exec_skips(monkeypatch):
    allo_guid = "allo-apr"
    member = SimpleNamespace(guid=allo_guid, Guid=allo_guid)
    src_apr = SimpleNamespace(
        guid="apr-1", Guid="apr-1",
        FirstAllomorphRA=member, RestOfAllosRS=[], AllomorphsRS=[])
    src_allo = SimpleNamespace(guid=allo_guid, Guid=allo_guid)

    def _source_aprs(_source):
        return [src_apr]

    monkeypatch.setattr(owned, "_source_aprs", _source_aprs)
    monkeypatch.setattr(owned, "_apr_member_fields",
                        lambda apr: [("FirstAllomorphRA", member)])
    monkeypatch.setattr(owned, "_get_copy_set", lambda _ctx: {})
    ctx, exec_skips = _ctx_with_exec_skips()
    ctx.source_handle = object()

    owned._plan_aprs_for_allomorph_decisions(src_allo, ctx, {}, None)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.category == GrammarCategory.ADHOC_COMPOUND_RULES
    assert sk.source_guid == "apr-1"
    assert "FirstAllomorphRA" in sk.detail