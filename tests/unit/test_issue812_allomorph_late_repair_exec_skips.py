"""Issue #812: late allomorph repair reaches exec_skips when dropped is None."""

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, SkipReason


class _Obj:
    def __init__(self, guid):
        self.guid = guid
        self.Name = None


class _Seq(list):
    def Add(self, x):
        self.append(x)


def test_late_allomorph_absent_env_reaches_exec_skips(monkeypatch):
    monkeypatch.setattr(categories, "_cast_to_concrete", lambda o: o)
    e1 = _Obj("e1")
    src = SimpleNamespace(guid="al", PhoneEnvRC=[e1], PositionRS=[],
                          StemNameRA=None)
    tgt = SimpleNamespace(guid="al", PhoneEnvRC=_Seq(), PositionRS=_Seq(),
                          StemNameRA=None)
    ctx = SimpleNamespace(_exec_skips=[])
    skips: list = []
    categories._repair_one_allomorph(
        src, tgt, "al", {}, None, None, skips, context=ctx)
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.STEMS
    assert skip.source_guid == "al"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "PhoneEnvRC" in skip.detail
    assert "e1" in skip.detail
    assert skips == []