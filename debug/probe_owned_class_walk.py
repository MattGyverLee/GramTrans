"""Read-only owned-class CLOSURE walk for feature 035 (FR-149: tracked evidence).

Computes the fixpoint of "classes owned by the in-scope set" over the LCM
metadata cache, and counts live instances in two projects.

Seed S = coverage-floor.json in_scope_classes + SEED_IN (domain-ruled IN).
Loop: frontier = owned_by(S) - S - RULED_OUT; add frontier to S provisionally
(recording its level) until the frontier is empty.

Method (same as cycle7-verification): IFwMetaDataCacheManaged GetFields(clid,
True, All); skip virtual fields; keep types 23/25/27 (owning atomic/collection/
sequence); GetDstClsId expanded to every subclass through GetBaseClsId.

SAFETY: every open is read-only (debug.fullsweep.fieldplane.open_project_readonly,
writeEnabled=False); Target* and Esperanto are refused.

Usage:  python debug/probe_owned_class_walk.py            # prints JSON + tables
        python debug/probe_owned_class_walk.py --json out.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

PROJECTS = ("Ejagham Mini", "Mbugwe LizzieHC practice")
_FORBIDDEN = re.compile(r"^(Target([0-9]+)?|Esperanto)$")

#: Domain-ruled IN (cycle7-domain R1) plus CmDomainQ (lead).
SEED_IN = ("PhCode", "CmTranslation", "MoAffixProcess", "FsComplexValue",
           "PhIterationContext", "PhPhonRuleFeat", "CmPerson", "CmDomainQ")

#: Every other class in cycle7-verification's table: ruled OUT.
RULED_OUT = frozenset({
    "CmAgentEvaluation", "CmAnnotationDefn", "CmPossibilityList", "ChkTerm",
    "CmCustomItem", "CmLocation", "CmMedia", "CmMediaContainer",
    "FsNegatedValue", "FsOpenValue", "FsDisjunctiveValue", "FsSharedValue",
    "FsFeatureSpecification", "FsFeatStrucDisj", "PhPhonContext",
    "PhSimpleContext", "MoAffixForm", "MoForm", "MoDerivStepMsa",
    "MoMorphSynAnalysis", "MoReferralRule", "MoDeriv", "MoAdhocProhib",
    "Note", "Publication", "PubHFSet", "StFootnote", "StJournalText",
    "ScrFootnote", "ScrTxtPara", "StPara",
    # CmObject-typed (untyped) owning field StTxtPara.AnalyzedTextObjects:
    # not expandable to a class set; ignored as in cycle7-verification.
    "CmObject",
})
OWNING = (23, 25, 27)


def _guard(name):
    if _FORBIDDEN.match(name.strip()):
        raise SystemExit("REFUSING to open %r" % name)


def _metadata(proj):
    """Return (owned_edges, abstract, counts) for one open project.

    owned_edges: {class: {(owner_field, dst_class), ...}} with dst expanded to
    all subclasses (concrete + abstract).
    """
    from SIL.LCModel import ICmObjectRepository
    from SIL.LCModel.Infrastructure import IFwMetaDataCacheManaged
    from SIL.LCModel.Core.Cellar import CellarPropertyTypeFilter

    cache = proj.Cache
    mdc = IFwMetaDataCacheManaged(cache.MetaDataCacheAccessor)
    all_f = int(CellarPropertyTypeFilter.All)
    names, abstract, base = {}, {}, {}
    for clid in range(0, 20000):
        try:
            n = mdc.GetClassName(clid)
        except Exception:  # noqa: BLE001 -- no class at this id
            continue
        if not n:
            continue
        names[clid] = str(n)
        abstract[str(n)] = bool(mdc.GetAbstract(clid))
        try:
            base[clid] = int(mdc.GetBaseClsId(clid))
        except Exception:  # noqa: BLE001 -- CmObject has no base class
            base[clid] = 0

    def subclasses(clid):
        out = {clid}
        for c in names:
            x = c
            while x:
                if x == clid:
                    out.add(c)
                    break
                x = base.get(x, 0)
        return out

    edges = {}
    for clid, cname in names.items():
        e = set()
        for flid in mdc.GetFields(clid, True, all_f):
            fi = int(flid)
            if mdc.get_IsVirtual(fi):
                continue
            if (int(mdc.GetFieldType(fi)) & 0x1F) not in OWNING and \
                    int(mdc.GetFieldType(fi)) not in OWNING:
                continue
            dst = int(mdc.GetDstClsId(fi))
            if dst not in names:
                continue
            fld = "%s.%s" % (names[int(mdc.GetOwnClsId(fi))], mdc.GetFieldName(fi))
            for sc in subclasses(dst):
                e.add((fld, names[sc]))
        edges[cname] = e

    repo = proj.project.ServiceLocator.GetService(ICmObjectRepository)
    counts = Counter(str(o.ClassName) for o in repo.AllInstances())
    return edges, abstract, counts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    args = ap.parse_args()
    from debug.fullsweep.fieldplane import open_project_readonly

    floor = json.loads((ROOT / "specs/035-fullsweep-fidelity/contracts/"
                        "coverage-floor.json").read_text(encoding="utf-8"))
    seed = set(floor["in_scope_classes"]) | set(SEED_IN)

    per_proj = {}
    for name in PROJECTS:
        _guard(name)
        proj, close = open_project_readonly(name)
        try:
            per_proj[name] = _metadata(proj)
        finally:
            close()
    edges, abstract, _ = per_proj[PROJECTS[0]]

    S, level, owner_of, frontiers = set(seed), {c: 1 for c in seed}, {}, []
    lvl = 1
    while True:
        lvl += 1
        found = {}
        for owner in sorted(S):
            for fld, dst in sorted(edges.get(owner, ())):
                if dst not in S and dst not in RULED_OUT and dst not in found:
                    found[dst] = fld
        if not found:
            break
        for c, f in found.items():
            S.add(c)
            level[c] = lvl
            owner_of[c] = f
        frontiers.append((lvl, sorted(found)))

    rows = []
    for lv, classes in frontiers:
        for c in classes:
            rows.append({
                "level": lv, "class": c, "owner_field": owner_of[c],
                "abstract": abstract.get(c),
                **{p: per_proj[p][2].get(c, 0) for p in PROJECTS},
            })
    seed_rows = [{"class": c, "abstract": abstract.get(c),
                  **{p: per_proj[p][2].get(c, 0) for p in PROJECTS}}
                 for c in SEED_IN]
    out = {"seed_in": seed_rows, "frontier": rows,
           "fixpoint_levels": len(frontiers)}
    if args.json:
        Path(args.json).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
