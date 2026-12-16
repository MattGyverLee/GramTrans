"""Issue #307 live check (attended, DESTRUCTIVE: restores and writes Target).

Restores Target, transfers the inflection features first (so the MsEnv feature
value resolves), then transfers affixes with a fault injected into the
MsEnvFeaturesOA write, and checks the drop records Preview and Move produce.

PREREQ: the Ejagham028Src fixture populated by `debug/build028_fixture.py --write`.

NOTE (#317): the shipped resolver never resolves a value live, so this script
substitutes a corrected one in-process. Without that the faults are unreachable.

Run one mode at a time:
    set GRAMTRANS_E2E=1 && python debug/run307_live.py MODE

    unavailable  factories unobtainable  -> same field drop in Preview and Move
    create       structure create fails  -> Preview clean, Move field drop
    spec         feature-value create fails -> Preview clean, Move spec drop
    ok           no fault                -> no drop, field populated
"""
from __future__ import annotations

import os
import sys

import run028_live as base  # also puts src/ and tests/integration on sys.path

MODES = ("unavailable", "create", "spec", "ok")


def _resolve_with_cast(target, src_feat, src_val):
    """`owned._resolve_msenv_closed_value` with the `IFsClosedFeature` cast it
    lacks. Uncast, `FeaturesOC` yields `IFsFeatDefn`, `ValuesOC` is invisible,
    nothing ever resolves live, and the #307 write paths are unreachable."""
    from SIL.LCModel import IFsClosedFeature
    from gramtrans.Lib import references
    guid = references._guid_str
    for feat in target.Cache.LangProject.MsFeatureSystemOA.FeaturesOC:
        if feat.ClassName == "FsClosedFeature" and guid(feat) == guid(src_feat):
            for val in IFsClosedFeature(feat).ValuesOC:
                if guid(val) == guid(src_val):
                    return feat, val
    return None, None


class _Boom:
    def Create(self, *_args):
        raise RuntimeError("#307 injected create failure")


def _drops(obj):
    return [(d.owner_guid, d.item_guid, d.reason) for d in obj.dropped_items
            if d.field_name == "MsEnvFeaturesOA"]


def main():
    mode = sys.argv[1] if len(sys.argv) == 2 else ""
    if mode not in MODES or os.environ.get("GRAMTRANS_E2E") != "1":
        print(__doc__)
        return 3
    from gramtrans.Lib import models, owned
    from harness import restore

    if not base.diagnose("SOURCE", base.SOURCE)["MsEnvFeaturesOA"]:
        print("[ERROR] source fixture has no MsEnvFeaturesOA")
        return 2
    restore.restore_target(base.TARGET, backup_path=str(base.BACKUP))

    # Pass 1: features only. run_transfer() imports Selection at call time.
    real_selection = models.Selection
    models.Selection = lambda categories: real_selection(
        categories={models.GrammarCategory.INFLECTION_FEATURES: True})
    try:
        base.run_transfer()
    finally:
        models.Selection = real_selection
    pre = base.diagnose("after features-only Move")["MsEnvFeaturesOA"]

    # Pass 2: affixes, with the fault injected.
    owned._resolve_msenv_closed_value = _resolve_with_cast
    real = owned._msenv_feature_factories
    owned._msenv_feature_factories = {
        "unavailable": lambda t: None,
        "create": lambda t: (_Boom(), real(t)[1]),
        "spec": lambda t: (real(t)[0], _Boom()),
        "ok": real,
    }[mode]
    try:
        plan, report = base.run_transfer()
    finally:
        owned._msenv_feature_factories = real
    post = base.diagnose("after affix Move")["MsEnvFeaturesOA"]

    preview, move = _drops(plan), _drops(report)
    print("[307] mode=%s populated %d -> %d\n  preview=%s\n  move=%s"
          % (mode, pre, post, preview, move))
    expected = {
        "unavailable": owned._MSENV_FEATSTRUC_UNCREATABLE_REASON,
        "create": owned._MSENV_FEATSTRUC_WRITE_FAILED_REASON,
        "spec": owned._MSENV_FEATSPEC_WRITE_FAILED_REASON,
    }.get(mode)
    if mode == "ok":
        ok = not preview and not move and post > pre
    else:
        # `post` is not asserted: flexicon's Allomorphs.ApplySyncableProperties
        # usually fills this field before the leg runs (#317), so the value can
        # be present even though the leg reports it dropped.
        ok = (bool(move) and {r for _, _, r in move} == {expected}
              and preview == (move if mode == "unavailable" else []))
    print("[%s] issue #307 live check: %s" % ("PASS" if ok else "FAIL", mode))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
