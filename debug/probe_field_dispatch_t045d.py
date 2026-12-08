"""RETIRED by T045i -- see the SystemExit in ``main``. Original description:

Read-only, LIVE-EXECUTION smoke test for T045d
(specs/035-fullsweep-fidelity/tasks.md) -- ``debug/fullsweep/field_dispatch.py``'s
``build_field_source``, the live ``field_source(cls, guid)`` reader
``debug/fullsweep/census.py``'s ``census_fields`` requires.

Mirrors ``debug/probe_field_census_api.py``'s pattern: this script is the
live half of a feature whose pytest suite (``tests/unit/test_035_field_dispatch.py``)
is deliberately offline-only (no FLEx project, no LCM). A reader that has
never executed against live LCM is not done, so this script is what proves
it -- it opens a project, runs ``census.census_fields`` end to end over a
handful of in-scope classes via the real dispatch table, and prints the
counts and the three-mandated-class unreachable status.

SAFETY (read-only by construction):
  * ``OpenProject`` is always called with ``writeEnabled=False``; there is no
    flag to change this.
  * No Save/Commit/Undo/Redo/mutating operation class is imported or used.
  * Unlike ``debug/probe_field_census_api.py``, this script does NOT carry a
    ``^Target([0-9]+)?$`` project-name refusal -- T045d's task text calls
    that refusal out as a trap not to inherit, since the sweep's whole job is
    reading a project named ``Target<N>``. This script only ever opens the
    hardcoded default (``Ejagham Mini``) unless a caller explicitly names a
    different project, and even then only ever read-only.

Usage
-----
    python debug/probe_field_dispatch_t045d.py [--project "Ejagham Mini"]
"""
from __future__ import annotations

import argparse
import sys


def _open_readonly(name: str):
    import flexicon
    flexicon.FLExInitialize()
    try:
        from SIL.WritingSystems import Sldr  # noqa: PLC0415
        if not Sldr.IsInitialized:
            Sldr.Initialize(True)
    except Exception:  # noqa: BLE001 -- SLDR init is best-effort
        pass
    from flexicon import FLExProject  # noqa: PLC0415
    proj = FLExProject()
    proj.OpenProject(projectName=name, writeEnabled=False)
    return proj


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default="Ejagham Mini")
    args = parser.parse_args(argv)

    # sys.path bootstrap so `debug.fullsweep` is importable when run as a
    # bare script (mirrors debug/fullsweep/__init__.py's own bootstrap).
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    raise SystemExit(
        "RETIRED (T045i): this probe fed field_dispatch's GetSyncableProperties "
        "reader to census.census_fields, which now requires the class-agnostic "
        "field_reader (an object's keys must equal the class field set, and the "
        "syncable keys do not). Use debug/fullsweep/fieldplane.gather_field_plane_side "
        "or field_reader.FieldReader instead. field_dispatch itself is kept as the "
        "record of the flexicon defects it found.")


if __name__ == "__main__":
    sys.exit(main())
