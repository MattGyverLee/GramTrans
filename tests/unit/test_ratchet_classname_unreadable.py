"""Class-wide ratchet: unreadable ClassName is never absent/match/mismatch.

The #947-#977 slice family (plus #979) was one principle arriving hourly:
a live LCM object's static pythonnet wrapper may hide ``ClassName``, and
every raw read treated that as classless -- identity guards skipped,
GUID reuse proceeded unverified, referents were discarded, repairs never
ran. The #935/#946 fences missed it because they enumerated read-failure
*reporting* seams (cast/getter/GUID-lookup failures reaching a sink);
a hidden ``ClassName`` usually does not raise at all -- ``getattr``
answers None/"" and the branch silently takes the absent/mismatch arm,
so no failure ever reached a sink for those fences to see.

This fence enumerates, from source (AST, per-row parametrize -- no census
count), EVERY ``ClassName`` read site under ``src/gramtrans``: attribute
reads and ``getattr(..., "ClassName", ...)``. Each enclosing function must
classify below as:

* ``ladder`` -- reads through ``ICmObject`` (the interface that declares
  ``ClassName``) with a fake fallback, or cast-verifies when unreadable;
* ``explicit`` -- the ICmObject ladder is tried first (checked in
  source), then unreadable reaches a named refuse/report/degrade path
  in the same function (marker checked in source). Ladder-first is
  load-bearing: census (#1000) was classified explicit on its loud
  CensusError alone, but a hidden static ``ClassName`` is readable
  through ``ICmObject``, so the loud failure was spurious -- explicit
  without the ladder is how that slice escaped this fence;
* ``label`` -- the read only names a report row; no identity decision
  branches on it (marker checked in source).

A new raw read in an unclassified function fails its row (fail closed):
route it through the module's ladder helper (``categories._class_name_of``
/ ``_class_ok_unreadable``, ``selection._rule_class_name``,
``matcher._class_name``, ``transfer._resolved_class_name``, ...) or
classify it here with its reason. Classification entries are
stale-checked: an entry whose function no longer reads ``ClassName``, or
whose evidence marker vanished, fails instead of rotting.
"""

from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace

import pytest

_SRC = Path(__file__).resolve().parents[2] / "src" / "gramtrans"

# (relpath, function) -> (kind, evidence marker that must appear in the
# function's source, reason)
_CLASSIFIED = {
    # --- categories: the shared ladder and its cast helpers ---
    ("Lib/categories.py", "_class_name_of"):
        ("ladder", "ICmObject", "the shared ClassName ladder itself"),
    ("Lib/categories.py", "_class_matches"):
        ("explicit", "_class_name_of",
         "ladder + raising-read probe; live-unreadable refuses (#951)"),
    ("Lib/categories.py", "_cast_to_concrete"):
        ("ladder", '"ICmObject"', "raw miss retries through ICmObject cast"),
    ("Lib/categories.py", "_cast_rule_concrete"):
        ("ladder", "ICmObject",
         "ICmObject-direct; uncast return only for fakes/broken live, "
         "whose members downstream reads report"),
    ("Lib/categories.py", "_cast_msa_concrete"):
        ("ladder", "ICmObject", "same posture as _cast_rule_concrete"),
    ("Lib/categories.py", "_rule_subclass_info"):
        ("explicit", "unrecognised ClassName",
         "ICmObject ladder; unknown class raises, never defaults"),
    ("Lib/categories.py", "adhoc_compound_rules_dependencies"):
        ("ladder", "ICmObject", "ICmObject ladder with fake fallback"),
    ("Lib/categories.py", "natural_classes_execute_action"):
        ("explicit", "_class_name_of",
         "ladder first; raw probe only to log the exception before the "
         "#27 logged PhNCSegments default"),
    ("Lib/categories.py", "_entry_type_factory_for_source"):
        ("explicit", "on_error",
         "ICmObject ladder; unreadable reported via on_error"),
    # --- census: unreadable is a loud CensusError / named unresolved ---
    ("Lib/census.py", "_census_class_name"):
        ("ladder", "ICmObject",
         "census shared ladder (#1000); None -> CensusError / UNRESOLVED upstream"),
    ("Lib/annotations.py", "_class_name"):
        ("ladder", "_anc_class_name",
         "references ladder first, fake attr fallback after (#1000 audit)"),
    # --- cast-verified dispatch ---
    ("Lib/custom_values.py", "_is_st_text"):
        ("ladder", "IStText", "live objects cast-verified, not name-trusted"),
    # --- module ladders ---
    ("Lib/matcher.py", "_class_name"):
        ("ladder", "ICmObject", "matcher ladder (#963)"),
    ("Lib/merge_preview.py", "_class_name"):
        ("ladder", "ICmObject", "merge-preview ladder"),
    ("Lib/owned.py", "_owner_class_name"):
        ("ladder", "ICmObject", "owned ladder, mirrors _class_name_of"),
    ("Lib/references.py", "_anc_class_name"):
        ("ladder", "ICmObject", "residue-carrier dispatch ladder"),
    ("Lib/selection.py", "_rule_class_name"):
        ("ladder", "ICmObject", "selection ladder (#977/#979)"),
    ("Lib/transfer.py", "_resolved_class_name"):
        ("ladder", "ICmObject", "planned-destination ladder (#961)"),
    ("Lib/preview.py", "_safe_class_name"):
        ("ladder", "icm_object(obj).ClassName",
         "ICmObject ladder; '' is the explicit unreadable answer"),
    ("Lib/preview.py", "_dep_ref_kind"):
        ("ladder", "ICmObject", "ICmObject ladder with fake fallback"),
    ("Lib/residue.py", "apply_residue"):
        ("explicit", "ICmObject",
         "unreadable falls to the loud ICmObject path, never Carrier B "
         "by silence"),
    ("Lib/wordforms.py", "_classify_token"):
        ("explicit", "ICmObject",
         "ICmObject recovery; still-unreadable reported as dropped"),
    ("Lib/wordforms.py", "_typed"):
        ("explicit", "ICmObject",
         "ICmObject recovery before expect_class refusal (#953)"),
    # --- ICmObject-direct, failure is loud/recorded ---
    ("Lib/preview.py", "_classname_of"):
        ("explicit", "ICmObject", "raises on unreadable; callers report"),
    ("Lib/transfer.py", "_classname_of"):
        ("explicit", "ICmObject", "raises on unreadable; callers report"),
    ("Lib/preview.py", "_cast_to_concrete_preview"):
        ("ladder", "_ICO(obj).ClassName",
         "ICmObject-direct cast; uncast return for fakes"),
    ("Lib/references.py", "_target_list_by_owner_flid"):
        ("explicit", "errors",
         "ICmObject-direct; unexpected failure recorded in errors"),
    # --- idempotency guard (#947/#949) ---
    ("Lib/transfer.py", "_idempotency_reuse_existing_object"):
        ("explicit", "_IDEMPOTENCY_CASTERS",
         "unreadable cast-verified or refused with warning, never "
         "treated as wrong-class/absent silently"),
    ("Lib/transfer.py", "_idempotency_existing_classname_label"):
        ("label", '"?"', "warning text only; decision already made"),
    # --- report-row labels: no identity branch ---
    ("Lib/transfer.py", "_drop"):
        ("label", "item_name=", "dropped-row name only"),
    ("Lib/transfer.py", "_enrich_one_collection"):
        ("label", "item_name=", "dropped-row name only"),
}


def _sites():
    """{(relpath, function): [lineno, ...]} for every ClassName read."""
    rows = {}
    for path in sorted(_SRC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        funcs = [(n.lineno, n.end_lineno, n.name)
                 for n in ast.walk(tree)
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]

        def enclosing(lineno):
            cands = [f for f in funcs if f[0] <= lineno <= f[1]]
            if not cands:
                return "<module>"
            return min(cands, key=lambda f: f[1] - f[0])[2]

        for node in ast.walk(tree):
            is_attr = (isinstance(node, ast.Attribute)
                       and node.attr == "ClassName"
                       and isinstance(node.ctx, ast.Load))
            is_getattr = (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "getattr"
                and len(node.args) >= 2
                and isinstance(node.args[1], ast.Constant)
                and node.args[1].value == "ClassName")
            # Dynamic ladder: ``for attr in ("ClassName", "class_name")``
            # + ``getattr(obj, attr)`` hides the read from the two shapes
            # above (annotations._class_name escaped enumeration until
            # the #1000 audit). A tuple/list naming ClassName is a read.
            is_attr_tuple = (
                isinstance(node, (ast.Tuple, ast.List))
                and any(isinstance(e, ast.Constant)
                        and e.value == "ClassName" for e in node.elts))
            if is_attr or is_getattr or is_attr_tuple:
                rel = path.relative_to(_SRC).as_posix()  # Windows CI too
                rows.setdefault((rel, enclosing(node.lineno)),
                                []).append(node.lineno)
    return rows


def _function_source(relpath, function):
    path = _SRC / relpath
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    lines = text.splitlines()
    for node in ast.walk(tree):
        if (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == function):
            return "\n".join(lines[node.lineno - 1:node.end_lineno])
    return ""


_SITES = _sites()


@pytest.mark.parametrize(
    "row", sorted(_SITES), ids=lambda r: f"{r[0]}:{r[1]}")
def test_every_classname_read_site_is_classified(row):
    assert row in _CLASSIFIED, (
        f"{row[0]}:{row[1]} reads ClassName at lines {_SITES[row]} but is "
        "not classified in the ClassName-unreadable ratchet. Route it "
        "through the module ladder helper, or classify it with the "
        "refuse/report/degrade path unreadable takes.")
    kind, marker, _reason = _CLASSIFIED[row]
    assert kind in ("ladder", "explicit", "label")
    source = _function_source(*row)
    if kind == "explicit":
        # Ladder first, loud path second (#1000): an explicit-only
        # classification must still try ICmObject (or a ladder helper /
        # cast verification), else a readable-but-hidden ClassName
        # takes the refuse path spuriously.
        assert any(m in source for m in (
            "ICmObject", "_class_name_of", "_IDEMPOTENCY_CASTERS")), (
            f"{row[0]}:{row[1]} classified explicit without the "
            "ICmObject ladder -- route the read through the ladder "
            "first, then keep the named refuse/report path for "
            "genuinely unreadable objects (#1000).")
    assert marker in source, (
        f"{row[0]}:{row[1]} classified {kind} on marker {marker!r}, but "
        "the marker is gone -- the classification is stale or the "
        "posture regressed.")


@pytest.mark.parametrize(
    "row", sorted(_CLASSIFIED), ids=lambda r: f"{r[0]}:{r[1]}")
def test_no_stale_classification(row):
    assert row in _SITES, (
        f"{row[0]}:{row[1]} is classified in the ClassName-unreadable "
        "ratchet but no longer reads ClassName -- remove the stale entry.")


# ---------------------------------------------------------------------------
# Behavioural pins for the shared posture and the audit-found instances
# (the ones no slice issue mentioned, plus #979).
# ---------------------------------------------------------------------------

from gramtrans.Lib import categories, merge_preview, owned, selection  # noqa: E402


class _Raising:
    @property
    def ClassName(self):
        raise OSError("host read failure")


def test_ladder_recovers_fake_class_name_and_none_is_unreadable():
    assert categories._class_name_of(
        SimpleNamespace(class_name="MoEndoCompound")) == "MoEndoCompound"
    assert categories._class_name_of(
        SimpleNamespace(ClassName=None,
                        class_name="LexEntry")) == "LexEntry"
    assert categories._class_name_of(_Raising()) is None
    assert categories._class_name_of(SimpleNamespace()) is None
    assert selection._rule_class_name(_Raising()) == ""
    assert owned._owner_class_name(_Raising()) is None


def test_class_ok_unreadable_posture():
    ok = categories._class_ok_unreadable
    assert ok(SimpleNamespace(ClassName="PartOfSpeech"), "PartOfSpeech")
    assert not ok(SimpleNamespace(ClassName="LexEntry"), "PartOfSpeech")
    # Classless fake: tolerated for GUID/natural-key guards, not swept in
    # by enumeration membership checks.
    assert ok(SimpleNamespace(), "PartOfSpeech")
    assert not ok(SimpleNamespace(), "PartOfSpeech", fake_ok=False)
    assert ok(SimpleNamespace(), None)


def test_adhoc_group_sort_uses_ladder_979(monkeypatch):
    group = SimpleNamespace(guid="g", class_name="MoAdhocProhibGr")
    leaf = SimpleNamespace(guid="l", class_name="MoAlloAdhocProhib")
    monkeypatch.setattr(
        categories, "_rules_enumerate_all",
        lambda source: [group, leaf])
    # adhoc_compound_rules_enumerate_source may filter/dedupe; the sort
    # must still place the group after the leaf.
    ctx = SimpleNamespace(source_handle=object())
    sel = SimpleNamespace(leaf_picks_for=lambda category: None)
    result = categories.adhoc_compound_rules_enumerate_source(ctx, sel)
    assert [getattr(o, "guid", None) for o in result][-1] == "g"


def test_repoint_two_unreadable_classes_are_not_not_stale(monkeypatch):
    src = SimpleNamespace(guid="p1")
    tgt = SimpleNamespace(guid="p2")
    referent = SimpleNamespace(guid="p1", ClassName="PartOfSpeech")
    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: getattr(o, "guid", ""))
    # Live-unreadable on both sides: neither not-stale nor re-point.
    monkeypatch.setattr(categories, "_is_dotnet", lambda o: True)
    outcome, _ = categories.classify_ref_repoint(
        src, tgt, {"p1": referent})
    assert outcome == categories.REPOINT_SKIP_UNRESOLVED
    # Classless fakes keep the offline path.
    monkeypatch.setattr(categories, "_is_dotnet", lambda o: False)
    outcome, ref = categories.classify_ref_repoint(
        src, tgt, {"p1": referent})
    assert outcome == categories.REPOINT and ref is referent


def test_complex_type_ra_refuses_live_unreadable(monkeypatch):
    feat = SimpleNamespace(guid="f1")
    monkeypatch.setattr(categories, "_target_ms_feature_system",
                        lambda target, on_error=None: SimpleNamespace(
                            FeaturesOC=[feat], TypesOC=[]))
    monkeypatch.setattr(categories, "_find_target_obj_by_guid",
                        lambda objs, guid: feat if objs else None)
    monkeypatch.setattr(categories, "_is_dotnet", lambda o: True)
    outcome, _f, _t, detail = categories._classify_complex_type_ra(
        object(), "f1", "t1")
    assert outcome == categories.TYPE_RA_CONFLICT
    assert "could not be read" in detail


def test_merge_preview_complex_value_uses_ladder():
    assert merge_preview._is_complex_value(
        SimpleNamespace(class_name="FsComplexValue"))
    assert not merge_preview._is_complex_value(
        SimpleNamespace(class_name="FsClosedValue"))
