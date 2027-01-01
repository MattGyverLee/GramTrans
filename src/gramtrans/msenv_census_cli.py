"""Issue #139 live census: MsEnvFeaturesOA source-vs-destination report.

    python -m gramtrans.msenv_census_cli --source <project> \
        --destination <project> [--out census.json]

Read-only. Run it live (FieldWorks host, restored Target) after a Move
to confirm the owned create leg -- sole create-path writer since #139,
flexicon's create-path leg deleted -- carried every complex spec and
structure TypeRA, and that each endpoint it REPORT_DROPPED is exactly
a destination gap listed here (no duplicate, no lost report).

The counting core (`census_msenv` / `diff_msenv`) is duck-typed and
unit-tested offline; only `main` touches flexicon, lazily, mirroring
`census_cli`'s no-live-import-at-module-scope rule.
"""
from __future__ import annotations

import argparse
import json
import sys


def _guid(obj) -> str:
    for attr in ("guid", "Guid"):
        val = getattr(obj, attr, None)
        if val is not None and str(val):
            return str(val).lower()
    return ""


def _class_name(obj) -> str:
    # Route through the shared ClassName ladder (ClassName-unreadable
    # ratchet): unreadable live class reads degrade to "" here, which
    # the census counts as a closed spec -- a read-only report whose
    # gap diff still surfaces the owner, never a write decision.
    try:
        if __package__:
            from .Lib.categories import _class_name_of
        else:
            from Lib.categories import _class_name_of  # type: ignore
        return _class_name_of(obj) or ""
    except Exception:  # noqa: BLE001 -- census must not die on a read
        return ""


def _cast(obj, iface_name):
    try:
        import SIL.LCModel as lcm
        iface = getattr(lcm, iface_name, None)
        return iface(obj) if iface is not None else obj
    except Exception:  # noqa: BLE001 -- offline fakes pass through
        return obj


def _spec_rows(structure, depth=0):
    """[(kind, feature_guid, value_guid_or_nested_type_guid)] recursively."""
    rows = []
    fs = _cast(structure, "IFsFeatStruc")
    for spec in getattr(fs, "FeatureSpecsOC", None) or []:
        if _class_name(spec) == "FsComplexValue":
            cx = _cast(spec, "IFsComplexValue")
            nested = getattr(cx, "ValueOA", None)
            rows.append(("complex",
                         _guid(getattr(cx, "FeatureRA", None)),
                         _guid(getattr(nested, "TypeRA", None))
                         if nested is not None else ""))
            if nested is not None and depth < 8:
                rows.extend(_spec_rows(nested, depth + 1))
        else:
            cv = _cast(spec, "IFsClosedValue")
            rows.append(("closed",
                         _guid(getattr(cv, "FeatureRA", None)),
                         _guid(getattr(cv, "ValueRA", None))))
    return rows


def census_msenv(project) -> dict:
    """Per-owner MsEnvFeaturesOA census of one project handle.

    Returns {owner_guid: {"structure_guid", "type_guid", "specs":
    [[kind, feature_guid, value_or_nested_type_guid], ...]}} for every
    allomorph carrying a structure, plus counts under "_counts"."""
    owners: dict = {}
    try:
        entries = list(project.Cache.LangProject.LexDbOA.Entries)
    except (AttributeError, TypeError):
        entries = []
    for entry in entries:
        forms = list(getattr(entry, "AlternateFormsOS", None) or [])
        lf = getattr(entry, "LexemeFormOA", None)
        if lf is not None:
            forms.append(lf)
        for form in forms:
            allo = _cast(form, "IMoAffixAllomorph")
            structure = getattr(allo, "MsEnvFeaturesOA", None)
            if structure is None:
                continue
            owners[_guid(form)] = {
                "structure_guid": _guid(structure),
                "type_guid": _guid(getattr(structure, "TypeRA", None)),
                "specs": [list(r) for r in _spec_rows(structure)],
            }
    counts = {
        "owners_with_structure": len(owners),
        "typed_structures": sum(1 for o in owners.values()
                                if o["type_guid"]),
        "closed_specs": sum(1 for o in owners.values()
                            for s in o["specs"] if s[0] == "closed"),
        "complex_specs": sum(1 for o in owners.values()
                             for s in o["specs"] if s[0] == "complex"),
    }
    return {"owners": owners, "_counts": counts}


def diff_msenv(source: dict, destination: dict) -> dict:
    """Destination gaps vs source, per owner: missing structure, missing
    type, missing specs (multiset difference). Each gap here should
    correspond to exactly one REPORT_DROPPED / Skip from the Move."""
    gaps: dict = {}
    for owner, src in source["owners"].items():
        dst = destination["owners"].get(owner)
        if dst is None:
            gaps[owner] = {"missing_structure": True,
                           "missing_type": src["type_guid"],
                           "missing_specs": src["specs"]}
            continue
        missing_specs = list(src["specs"])
        for spec in dst["specs"]:
            if spec in missing_specs:
                missing_specs.remove(spec)
        missing_type = (src["type_guid"]
                        if src["type_guid"] != dst["type_guid"] else "")
        if missing_specs or missing_type:
            gaps[owner] = {"missing_structure": False,
                           "missing_type": missing_type,
                           "missing_specs": missing_specs}
    return {"gaps": gaps,
            "owners_with_gaps": len(gaps),
            "source_counts": source["_counts"],
            "destination_counts": destination["_counts"]}


def _open_read_only(project_name):
    from flexicon import FLExProject

    if __package__:
        from .Lib import census as _census
    else:
        from Lib import census as _census  # type: ignore
    _census._ensure_flex_initialized()
    handle = FLExProject()
    handle.OpenProject(projectName=project_name, writeEnabled=False)
    return handle


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="MsEnvFeaturesOA live census (issue #139), read-only.")
    parser.add_argument("--source", required=True)
    parser.add_argument("--destination", required=True)
    parser.add_argument("--out", default="")
    args = parser.parse_args(argv)
    censuses = {}
    for label, name in (("source", args.source),
                        ("destination", args.destination)):
        handle = _open_read_only(name)
        try:
            censuses[label] = census_msenv(handle)
        finally:
            try:
                handle.CloseProject()
            except Exception:  # noqa: BLE001 -- read-only census done
                pass
    report = diff_msenv(censuses["source"], censuses["destination"])
    text = json.dumps(report, indent=2, sort_keys=True)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    else:
        print(text)
    return 0 if report["owners_with_gaps"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
