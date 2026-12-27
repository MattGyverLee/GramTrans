"""Issue #825: late adhoc RestOf*RS Insert must read-back before counting a write."""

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

    def Insert(self, i, x):
        self.insert(i, x)


class _NoOpInsertSeq(_Seq):
    def Insert(self, i, x):  # noqa: ARG002 -- silent LCM no-op
        return None


def _rule(first=None, rest=()):
    return SimpleNamespace(guid="r1", FirstMorphemeRA=first,
                           RestOfMorphsRS=rest)


def _target(msas):
    entry = SimpleNamespace(MorphoSyntaxAnalysesOC=list(msas))
    lex = SimpleNamespace(Entries=[entry])
    return SimpleNamespace(Cache=SimpleNamespace(
        LangProject=SimpleNamespace(LexDbOA=lex)))


def test_silent_insert_noop_reports_drop_not_write():
    a, b = _Obj("a"), _Obj("b")
    src = _rule(a, [b])
    tgt = _rule(a, _NoOpInsertSeq())
    dropped = []
    n = categories._repair_adhoc_prohib_chain(
        src, tgt, "MoMorphAdhocProhib", _target([a, b]), dropped, [])
    assert n == 0
    assert list(tgt.RestOfMorphsRS) == []
    assert len(dropped) == 1
    assert dropped[0].field_name == "RestOfMorphsRS"
    assert dropped[0].item_guid == "b"
    assert "WRITE_FAILED" in dropped[0].reason
    assert "read-back" in dropped[0].reason


def test_silent_insert_noop_sinks_to_exec_skips_when_dropped_unwired():
    a, b = _Obj("a"), _Obj("b")
    src = _rule(a, [b])
    tgt = _rule(a, _NoOpInsertSeq())
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    n = categories._repair_adhoc_prohib_chain(
        src, tgt, "MoMorphAdhocProhib", _target([a, b]), None, [],
        context=ctx)
    assert n == 0
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.ADHOC_COMPOUND_RULES
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.source_guid == "r1"
    assert "RestOfMorphsRS" in sk.detail
    assert "WRITE_FAILED" in sk.detail