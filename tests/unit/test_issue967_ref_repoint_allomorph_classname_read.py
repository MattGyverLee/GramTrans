"""Issue #967: affix allomorphs must enter the stale-ref re-point sweep when ClassName is unreadable."""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace

from gramtrans.Lib import categories as c
from gramtrans.Lib.models import ConflictMode, GrammarCategory, Selection


class _Pos:
    def __init__(self, guid, cls="PartOfSpeech"):
        self.guid = guid
        self.ClassName = cls


class _HiddenClassName:
    """Live LCM shape: static wrapper hides ``ClassName`` on the uncast object."""


def _sel():
    return Selection(categories={GrammarCategory.AFFIXES: True},
                     category_conflict_modes={GrammarCategory.AFFIXES: ConflictMode.LINK},
                     repoint_stale_refs=True)


def test_compute_includes_allomorph_when_class_name_unreadable(monkeypatch):
    p1 = _Pos("p1")
    src_allo = _HiddenClassName()
    src_allo.guid = "a1"
    src_allo.MsEnvPartOfSpeechRA = p1
    entries = [SimpleNamespace(guid="e1", AlternateFormsOS=[],
                               LexemeFormOA=src_allo)]
    lp = SimpleNamespace(
        LexDbOA=SimpleNamespace(Entries=entries),
        PartsOfSpeechOA=SimpleNamespace(PossibilitiesOS=[p1]))
    src = SimpleNamespace(Cache=SimpleNamespace(LangProject=lp))

    t_p1 = _Pos("p1")
    t_p1.SubPossibilitiesOS = []
    tgt_allo = SimpleNamespace(guid="a1", ClassName="MoAffixAllomorph",
                               MsEnvPartOfSpeechRA=None)
    tgt_entries = [SimpleNamespace(guid="e1", AlternateFormsOS=[],
                                   LexemeFormOA=tgt_allo)]
    tgt_lp = SimpleNamespace(
        LexDbOA=SimpleNamespace(Entries=tgt_entries),
        PartsOfSpeechOA=SimpleNamespace(PossibilitiesOS=[t_p1]))
    tgt = SimpleNamespace(Cache=SimpleNamespace(LangProject=tgt_lp))

    class _FakeICmObject:
        def __init__(self, obj):
            self._obj = obj

        @property
        def ClassName(self):
            if self._obj is src_allo:
                return "MoAffixAllomorph"
            return getattr(self._obj, "ClassName", None)

    class _FakeIMoAffixAllomorph:
        def __init__(self, obj):
            self._obj = obj

        @property
        def MsEnvPartOfSpeechRA(self):
            return getattr(self._obj, "MsEnvPartOfSpeechRA", None)

    sil = types.ModuleType("SIL.LCModel")
    sil.ICmObject = _FakeICmObject
    sil.IMoAffixAllomorph = _FakeIMoAffixAllomorph
    monkeypatch.setitem(sys.modules, "SIL.LCModel", sil)
    monkeypatch.setattr(c, "_is_dotnet", lambda obj: obj is src_allo)

    rows = c.compute_ref_repoints(src, tgt, _sel())
    assert [r[2] for r in rows] == [c.REPOINT]


def test_stem_allomorph_still_excluded():
    p1 = _Pos("p1")
    src_allo = SimpleNamespace(guid="a1", ClassName="MoStemAllomorph",
                               MsEnvPartOfSpeechRA=p1)
    entries = [SimpleNamespace(guid="e1", AlternateFormsOS=[],
                               LexemeFormOA=src_allo)]
    lp = SimpleNamespace(
        LexDbOA=SimpleNamespace(Entries=entries),
        PartsOfSpeechOA=SimpleNamespace(PossibilitiesOS=[p1]))
    src = SimpleNamespace(Cache=SimpleNamespace(LangProject=lp))
    tgt = SimpleNamespace(Cache=SimpleNamespace(LangProject=lp))
    assert c.compute_ref_repoints(src, tgt, _sel()) == []