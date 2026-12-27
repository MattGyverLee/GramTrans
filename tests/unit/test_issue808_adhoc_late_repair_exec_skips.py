"""Issue #808: late adhoc-prohibition repair reaches exec_skips when dropped is None."""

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


def _rule(first=None, rest=()):
    return SimpleNamespace(guid="r1", FirstMorphemeRA=first,
                           RestOfMorphsRS=_Seq(rest))


def _target(msas):
    entry = SimpleNamespace(MorphoSyntaxAnalysesOC=list(msas))
    lex = SimpleNamespace(Entries=[entry])
    return SimpleNamespace(Cache=SimpleNamespace(
        LangProject=SimpleNamespace(LexDbOA=lex)))


def test_absent_rest_member_sinks_to_exec_skips_when_dropped_unwired():
    a, b = _Obj("a"), _Obj("b")
    src = _rule(a, [b])
    tgt = _rule()
    target = _target([a])
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    n = categories._repair_adhoc_prohib_chain(
        src, tgt, "MoMorphAdhocProhib", target, None, [], context=ctx)
    assert n == 1
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.ADHOC_COMPOUND_RULES
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.source_guid == "r1"
    assert "b" in sk.detail
    assert "member absent from target" in sk.detail