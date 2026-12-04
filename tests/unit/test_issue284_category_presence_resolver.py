"""#284 -- category presence behind one resolver.

Architecture deepen (local-substitutable): "Is this source category already
in the destination?" must be answered by one seam --
`categories._resolve_target_pos` (identity first, natural key second) -- and
every other module must stop open-coding a `POS.GetAll` scan for that
question.

T095/T106 already routed the *defective* source-GUID callers through
wrappers that called the seam. What remained was four identity-only
*copies* of the scan (`conflict` / `merge_preview` / `preview` /
`transfer`) plus a presence probe that re-scanned before falling back.
Callers still had to know whether their GUID was source-born or already a
destination identity, and pick a finder accordingly.

#284 collapses that: the local names become thin delegates. Provenance is
which kwargs are passed to the seam, not which module walks `POS.GetAll`.
Destination-GUID sites (T106 correct-as-is) keep omitting the natural-key
kwargs so Preview's recorded reuse cannot be re-derived (Principle III).
"""
from __future__ import annotations

import ast
import pathlib
import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import categories as cat_mod
from gramtrans.Lib import conflict as conflict_mod
from gramtrans.Lib import merge_preview as mp_mod
from gramtrans.Lib import preview as prev_mod
from gramtrans.Lib import transfer as xfer_mod

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src" / "gramtrans" / "Lib"

SRC_POS_G = "c46c8242-5555-4555-8555-cccccccccccc"
DST_POS_G = "d1ffe4e4-6666-4666-8666-dddddddddddd"


class _Pos:
    def __init__(self, guid, name=None):
        self.guid = guid
        self.Guid = guid
        self.ClassName = "PartOfSpeech"
        self.Name = name
        self.Owner = None
        self.AffixTemplatesOS = []
        self.AffixSlotsOC = []


class _PosAccessor:
    def __init__(self, poses):
        self._poses = list(poses)

    def GetAll(self, recursive=False):
        return list(self._poses)


class _Handle:
    def __init__(self, poses):
        self.POS = _PosAccessor(poses)


@pytest.fixture(autouse=True)
def offline_lcm():
    fake_lcm = types.ModuleType("SIL.LCModel")
    fake_lcm.ICmObject = lambda obj: obj
    fake_lcm.IPartOfSpeech = lambda obj: obj
    sys.modules.setdefault("SIL", types.ModuleType("SIL"))
    original = sys.modules.get("SIL.LCModel")
    sys.modules["SIL.LCModel"] = fake_lcm
    yield
    if original is None:
        sys.modules.pop("SIL.LCModel", None)
    else:
        sys.modules["SIL.LCModel"] = original


def _fn_source(module_name: str, fn_name: str) -> str:
    text = (SRC_DIR / module_name).read_text(encoding="utf-8")
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == fn_name:
            return ast.get_source_segment(text, node) or ""
    raise AssertionError("no function %s in %s" % (fn_name, module_name))


def _open_coded_getall_in(fn_source: str) -> bool:
    """True if the function body itself walks `*.POS.GetAll` (not a comment)."""
    tree = ast.parse(fn_source)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        if (isinstance(fn, ast.Attribute) and fn.attr == "GetAll"
                and isinstance(fn.value, ast.Attribute)
                and fn.value.attr == "POS"):
            return True
    return False


# ---------------------------------------------------------------------------
# 1. Behaviour: the one seam, and the thin delegates agree with it
# ---------------------------------------------------------------------------

def test_identity_hit_is_the_destination_object():
    dst = _Pos(DST_POS_G)
    target = _Handle([dst])
    got = cat_mod._resolve_target_pos(target, DST_POS_G)
    assert got is dst


def test_identity_miss_without_keywords_is_none():
    target = _Handle([_Pos(DST_POS_G)])
    assert cat_mod._resolve_target_pos(target, SRC_POS_G) is None


@pytest.mark.parametrize("finder", [
    conflict_mod._find_target_pos_by_guid,
    mp_mod._find_target_pos_by_guid,
    mp_mod._find_target_gram_cat_by_guid,
    prev_mod._find_pos_by_guid,
    xfer_mod._find_target_pos_by_guid,
])
def test_thin_delegates_match_the_seam_on_identity(finder):
    dst = _Pos(DST_POS_G)
    target = _Handle([dst])
    assert finder(target, DST_POS_G) is not None
    assert str(finder(target, DST_POS_G).Guid).lower() == DST_POS_G
    assert finder(target, SRC_POS_G) is None


def test_presence_probe_is_the_seam_not_a_second_scan():
    dst = _Pos(DST_POS_G)
    target = _Handle([dst])
    assert prev_mod._target_has_pos_guid(target, DST_POS_G) is True
    assert prev_mod._target_has_pos_guid(target, SRC_POS_G) is False
    body = _fn_source("preview.py", "_target_has_pos_guid")
    assert "_target_pos_for_source_guid(" in body
    assert not _open_coded_getall_in(body)


# ---------------------------------------------------------------------------
# 2. Structure: no module open-codes a presence scan; wrappers name the seam
# ---------------------------------------------------------------------------

_PRESENCE_FINDERS = [
    ("conflict.py", "_find_target_pos_by_guid"),
    ("merge_preview.py", "_find_target_pos_by_guid"),
    ("merge_preview.py", "_find_target_gram_cat_by_guid"),
    ("preview.py", "_find_pos_by_guid"),
    ("preview.py", "_target_has_pos_guid"),
    ("preview.py", "_target_pos_for_source_guid"),
    ("transfer.py", "_find_target_pos_by_guid"),
    ("transfer.py", "_target_pos_for_source_guid"),
]


@pytest.mark.parametrize("module_name,fn_name", _PRESENCE_FINDERS)
def test_presence_finders_do_not_open_code_pos_getall(module_name, fn_name):
    body = _fn_source(module_name, fn_name)
    assert not _open_coded_getall_in(body), (module_name, fn_name)


@pytest.mark.parametrize("module_name,fn_name", [
    ("conflict.py", "_find_target_pos_by_guid"),
    ("merge_preview.py", "_find_target_pos_by_guid"),
    ("preview.py", "_target_pos_for_source_guid"),
    ("transfer.py", "_target_pos_for_source_guid"),
])
def test_wrappers_name_the_canonical_seam(module_name, fn_name):
    body = _fn_source(module_name, fn_name)
    assert "_resolve_target_pos(" in body, (module_name, fn_name)


def test_canonical_seam_docstring_claims_the_role():
    doc = cat_mod._resolve_target_pos.__doc__ or ""
    assert "#284" in doc
    assert "category-presence seam" in doc.lower() or "presence seam" in doc.lower()


def test_gram_cat_finder_is_the_pos_finder():
    """GRAM_CATEGORIES is IPartOfSpeech under POS -- not a second scan."""
    body = _fn_source("merge_preview.py", "_find_target_gram_cat_by_guid")
    assert "_find_target_pos_by_guid" in body
    assert not _open_coded_getall_in(body)
