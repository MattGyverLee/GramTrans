"""Class-wide ratchet R6: no unverified collection Add/Insert.

The slice family (issues #837-#873 and their predecessors): an LCM
collection ``Add`` that silently no-ops was counted as landed because
nothing read the member back. Every site now goes through
``gramtrans.Lib.verified_write`` (``verified_add``/``verified_insert``/
``verified_write``), which confirms membership before success.

This fence enumerates every raw ``.Add(``/``.Insert(`` call in
``src/gramtrans`` from source (AST, per-row parametrize -- no census
count, the list grows with the code) and requires each row to be
either inside ``verified_write.py`` itself or an allowlisted
bespoke-verified site whose enclosing function still contains its
read-back. A new raw Add fails here, in the PR that introduces it,
with the fix named -- instead of becoming next hour's slice issue.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

_SRC = Path(__file__).resolve().parents[2] / "src" / "gramtrans"
_HELPER = "Lib/verified_write.py"

# (relative path, enclosing function, receiver source) -> reason the
# site's bespoke read-back already verifies the write. Every entry is
# stale-checked below: it must still match a raw site, and the
# enclosing function must still contain a read-back marker.
_ALLOWLIST = {
    ("Lib/categories.py", "_try_add_exception_features_oc_member", "exc_oc"):
        "_infl_feat_in_collection read-back + WRITE_FAILED drop",
    ("Lib/categories.py", "_repair_adhoc_prohib_chain", "tgt_rest"):
        "_late_ref_guid_chain position read-back + WRITE_FAILED drop",
    ("Lib/categories.py", "_insert_missing_in_order", "tgt_seq"):
        "chain position read-back + on_insert_failed drop callback",
    ("Lib/categories.py", "_repair_one_allomorph", "tgt_envs"):
        "_infl_feat_in_collection read-back + WRITE_FAILED drop",
    ("Lib/categories.py", "_wire_msa_slots", "target_msa.SlotsRC"):
        "_slots_absent_on_readback + WRITE_FAILED outcome/Skips",
    ("Lib/categories.py", "_run_infl_feature_link_pass", "feats_rc"):
        "_infl_feat_in_collection read-back; writes counted only confirmed",
    ("Lib/categories.py", "_phon_rule_apply_body", "new_rc"):
        "_infl_feat_in_collection read-back + dropped-rule-ref report",
    ("Lib/categories.py", "_repair_rule_input_poses", "tgt_rc"):
        "_infl_feat_in_collection read-back; landed counted only confirmed",
    ("Lib/transfer.py", "_overwrite_msa_slots", "new_ia.SlotsRC"):
        "_slots_absent_on_readback for both write and restore Adds",
}

_READBACK_MARKERS = (
    "readback", "read_back", "_infl_feat_in_collection",
    "_slots_absent_on_readback", "_late_ref_guid_chain", "_verify",
    "WRITE_FAILED", "confirmed",
)


def _raw_sites():
    """(relpath, function, receiver, lineno, function_source) per raw
    .Add/.Insert call outside the verified_write helper module."""
    rows = []
    for path in sorted(_SRC.rglob("*.py")):
        rel = path.relative_to(_SRC).as_posix()
        if rel == _HELPER:
            continue
        src = path.read_text(encoding="utf-8", errors="replace")
        if ".Add(" not in src and ".Insert(" not in src and "getattr" not in src:
            continue
        tree = ast.parse(src)
        funcs = {}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                seg = ast.get_source_segment(src, node) or ""
                for sub in ast.walk(node):
                    funcs.setdefault(id(sub), (node.name, seg))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr in ("Add", "Insert")):
                fname, fsrc = funcs.get(id(node), ("<module>", ""))
                recv = ast.get_source_segment(src, node.func.value) or "?"
                rows.append((rel, fname, recv, node.lineno, fsrc))
            elif (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "getattr"
                    and len(node.args) >= 2
                    and isinstance(node.args[1], ast.Constant)
                    and node.args[1].value in ("Add", "Insert")):
                # getattr(coll, "Add")(...) evades the attribute scan;
                # fetching the bound method is only legitimate inside
                # verified_write itself. Capability probes route through
                # verified_add and catch AttributeError instead (see
                # pictures._append_owned_picture, why this row exists).
                fname, fsrc = funcs.get(id(node), ("<module>", ""))
                recv = ast.get_source_segment(src, node.args[0]) or "?"
                rows.append((rel, fname, f'getattr({recv}, "Add")',
                             node.lineno, fsrc))
    return rows


_SITES = _raw_sites()


@pytest.mark.parametrize(
    "rel,fname,recv,lineno,fsrc",
    _SITES,
    ids=[f"{r}:{ln} {f} {recv}" for r, f, recv, ln, _ in _SITES],
)
def test_raw_add_insert_is_verified(rel, fname, recv, lineno, fsrc):
    key = (rel, fname, recv)
    assert key in _ALLOWLIST, (
        f"{rel}:{lineno} {fname}: raw {recv}.Add/Insert bypasses "
        f"verified_write -- a silent no-op would pass as landed. Route "
        f"it through gramtrans.Lib.verified_write.verified_add / "
        f"verified_insert and report failure via the site's drop/skip "
        f"sink, or (only with a bespoke read-back + failure report in "
        f"the same function) allowlist it in this test with the reason."
    )
    assert any(m in fsrc for m in _READBACK_MARKERS), (
        f"{rel}:{lineno} {fname}: allowlisted as bespoke-verified "
        f"({_ALLOWLIST[key]}) but the function no longer contains a "
        f"read-back marker -- the exemption is stale; route through "
        f"verified_write or restore the read-back."
    )


def test_allowlist_has_no_stale_entries():
    live = {(rel, fname, recv) for rel, fname, recv, _, _ in _SITES}
    stale = sorted(set(_ALLOWLIST) - live)
    assert not stale, (
        f"allowlist entries match no raw Add/Insert site (converted or "
        f"removed -- delete the exemption): {stale}"
    )
