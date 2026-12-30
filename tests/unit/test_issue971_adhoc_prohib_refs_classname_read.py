"""Issue #971: late adhoc-prohib repair includes rules when static ClassName is hidden."""

from __future__ import annotations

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


def _morph_rule(first=None, rest=()):
    return SimpleNamespace(guid="r1", FirstMorphemeRA=first,
                           RestOfMorphsRS=_Seq(rest))


def _lex_target(msas):
    entry = SimpleNamespace(MorphoSyntaxAnalysesOC=list(msas))
    lex = SimpleNamespace(Entries=[entry])
    return SimpleNamespace(Cache=SimpleNamespace(
        LangProject=SimpleNamespace(LexDbOA=lex)))


def test_late_repair_runs_when_static_class_name_hidden(monkeypatch):
    from gramtrans.Lib import categories

    a, b = _Obj("a"), _Obj("b")
    src = _morph_rule(a, [b])
    tgt = _morph_rule()

    def fake_enumerate(handle):
        if handle is source:
            return [src]
        return [tgt]

    monkeypatch.setattr(categories, "_rules_enumerate_all", fake_enumerate)
    monkeypatch.setattr(
        categories,
        "_class_name_of",
        lambda obj: "MoMorphAdhocProhib" if obj is src else None,
    )
    monkeypatch.setattr(categories, "_cast_rule_concrete", lambda r: r)
    monkeypatch.setattr(
        categories,
        "_guid_str_from",
        lambda o: "r1" if o in (src, tgt) else getattr(o, "guid", ""),
    )

    source = object()
    lex_target = _lex_target([a])
    exec_skips = []
    ctx = SimpleNamespace(source_handle=source, _exec_skips=exec_skips)
    n = categories._repair_adhoc_prohib_refs(
        ctx, lex_target, None, None, [])
    assert n == 1
    assert len(exec_skips) == 1
    assert exec_skips[0].category is GrammarCategory.ADHOC_COMPOUND_RULES
    assert exec_skips[0].reason is SkipReason.DEPENDENCY_UNRESOLVED


def test_non_adhoc_rule_still_skipped(monkeypatch):
    from gramtrans.Lib import categories

    src = SimpleNamespace(guid="r2", ClassName="MoEndoCompound")
    tgt = SimpleNamespace(guid="r2", ClassName="MoEndoCompound")
    chain_calls = []

    def fake_chain(*args, **kwargs):
        chain_calls.append(1)
        return 0

    monkeypatch.setattr(categories, "_repair_adhoc_prohib_chain", fake_chain)
    monkeypatch.setattr(
        categories, "_class_name_of", lambda obj: getattr(obj, "ClassName", None))
    monkeypatch.setattr(
        categories,
        "_rules_enumerate_all",
        lambda handle: [src] if handle is source else [tgt],
    )
    monkeypatch.setattr(
        categories,
        "_guid_str_from",
        lambda o: "r2" if o in (src, tgt) else getattr(o, "guid", ""),
    )

    source = object()
    ctx = SimpleNamespace(source_handle=source, _exec_skips=[])
    categories._repair_adhoc_prohib_refs(ctx, object(), None, None, [])
    assert chain_calls == []