"""Issue #833: ref-repoint MsEnvPartOfSpeechRA assign must read-back before write count."""

from types import SimpleNamespace

from gramtrans.Lib import categories as c
from gramtrans.Lib.models import ConflictMode, GrammarCategory, Selection, SkipReason


class _Pos:
    def __init__(self, guid, cls="PartOfSpeech"):
        self.guid = guid
        self.ClassName = cls


class _NoOpMsEnvPosAllo:
    def __init__(self, guid):
        self.guid = guid
        self.ClassName = "MoAffixAllomorph"
        self._pos = None

    @property
    def MsEnvPartOfSpeechRA(self):
        return self._pos

    @MsEnvPartOfSpeechRA.setter
    def MsEnvPartOfSpeechRA(self, value):  # noqa: ARG002 -- silent LCM no-op
        return None


def _proj(allos, poses):
    entries = [SimpleNamespace(guid="e" + a.guid, AlternateFormsOS=[],
                               LexemeFormOA=a) for a in allos]
    lp = SimpleNamespace(
        LexDbOA=SimpleNamespace(Entries=entries),
        PartsOfSpeechOA=SimpleNamespace(PossibilitiesOS=poses))
    return SimpleNamespace(Cache=SimpleNamespace(LangProject=lp))


def _sel():
    return Selection(categories={GrammarCategory.AFFIXES: True},
                     category_conflict_modes={
                         GrammarCategory.AFFIXES: ConflictMode.LINK},
                     repoint_stale_refs=True)


def test_silent_repoint_assign_reports_skip_not_write():
    p1 = _Pos("p1")
    p1.SubPossibilitiesOS = []
    tgt_allo = _NoOpMsEnvPosAllo("a1")
    src_allo = SimpleNamespace(guid="a1", ClassName="MoAffixAllomorph",
                               MsEnvPartOfSpeechRA=p1)
    src = _proj([src_allo], [p1])
    t_p1 = _Pos("p1")
    t_p1.SubPossibilitiesOS = []
    tgt = _proj([tgt_allo], [t_p1])
    ctx = SimpleNamespace(source_handle=src,
                          _run_plan=SimpleNamespace(selection=_sel()))
    skips = c._run_ref_repoint_pass(ctx, tgt)
    assert ctx._ref_repoint_writes == 0
    assert tgt_allo.MsEnvPartOfSpeechRA is None
    assert len(skips) == 1
    assert skips[0].reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "WRITE_FAILED" in skips[0].detail
    assert "read-back" in skips[0].detail


def test_silent_repoint_assign_also_sinks_to_exec_skips():
    p1 = _Pos("p1")
    p1.SubPossibilitiesOS = []
    tgt_allo = _NoOpMsEnvPosAllo("a1")
    src_allo = SimpleNamespace(guid="a1", ClassName="MoAffixAllomorph",
                               MsEnvPartOfSpeechRA=p1)
    src = _proj([src_allo], [p1])
    t_p1 = _Pos("p1")
    t_p1.SubPossibilitiesOS = []
    tgt = _proj([tgt_allo], [t_p1])
    exec_skips = []
    ctx = SimpleNamespace(source_handle=src,
                          _exec_skips=exec_skips,
                          _run_plan=SimpleNamespace(selection=_sel()))
    c._run_ref_repoint_pass(ctx, tgt)
    assert ctx._ref_repoint_writes == 0
    assert len(exec_skips) == 1
    assert exec_skips[0].source_guid == "a1"