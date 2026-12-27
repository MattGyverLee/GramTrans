"""Issue #827: late adhoc First*RA assign must read-back before counting a write."""

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, SkipReason


class _Obj:
    def __init__(self, guid):
        self.guid = guid
        self.Name = None


class _Seq(list):
    def Insert(self, i, x):
        self.insert(i, x)


class _NoOpFirstRa:
    def __init__(self, guid):
        self.guid = guid
        self._first = None
        self.RestOfMorphsRS = _Seq()

    @property
    def FirstMorphemeRA(self):
        return self._first

    @FirstMorphemeRA.setter
    def FirstMorphemeRA(self, value):  # noqa: ARG002 -- silent LCM no-op
        return None


def _target(msas):
    entry = SimpleNamespace(MorphoSyntaxAnalysesOC=list(msas))
    lex = SimpleNamespace(Entries=[entry])
    return SimpleNamespace(
        Cache=SimpleNamespace(LangProject=SimpleNamespace(LexDbOA=lex)))


def test_silent_first_ra_assign_reports_drop_not_write():
    head = _Obj("head")
    src = SimpleNamespace(guid="r1", FirstMorphemeRA=head, RestOfMorphsRS=[])
    tgt = _NoOpFirstRa("r1")
    dropped = []
    n = categories._repair_adhoc_prohib_chain(
        src, tgt, "MoMorphAdhocProhib", _target([head]), dropped, [])
    assert n == 0
    assert tgt.FirstMorphemeRA is None
    assert len(dropped) == 1
    assert dropped[0].field_name == "FirstMorphemeRA"
    assert dropped[0].item_guid == "head"
    assert "WRITE_FAILED" in dropped[0].reason
    assert "read-back" in dropped[0].reason


def test_silent_first_ra_assign_sinks_to_exec_skips_when_dropped_unwired():
    head = _Obj("head")
    src = SimpleNamespace(guid="r1", FirstMorphemeRA=head, RestOfMorphsRS=[])
    tgt = _NoOpFirstRa("r1")
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    n = categories._repair_adhoc_prohib_chain(
        src, tgt, "MoMorphAdhocProhib", _target([head]), None, [],
        context=ctx)
    assert n == 0
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.ADHOC_COMPOUND_RULES
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.source_guid == "r1"
    assert "FirstMorphemeRA" in sk.detail
    assert "WRITE_FAILED" in sk.detail