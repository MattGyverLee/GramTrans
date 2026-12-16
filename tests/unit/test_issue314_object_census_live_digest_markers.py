"""Issue #314: live .fwdata digest checks must carry pytest.mark.integration."""
from __future__ import annotations

import re
from pathlib import Path


_INTEGRATION_DIGEST_TESTS = frozenset({
    "test_each_baseline_is_reproducible_against_the_live_projects",
    "test_each_known_source_move_ends_at_a_committed_measurement",
    "test_the_artifacts_t078_supersedes_are_named_and_measured",
    "test_these_artifacts_are_the_ones_that_now_reproduce",
    "test_t107s_own_censuses_still_hash_to_their_projects",
})


def _functions_with_integration_marker(text: str) -> set[str]:
    lines = text.splitlines()
    marked: set[str] = set()
    for index, line in enumerate(lines):
        match = re.match(r"\s+def (test_\w+)", line)
        if not match:
            continue
        window = "\n".join(lines[max(0, index - 8) : index])
        if "@pytest.mark.integration" in window:
            marked.add(match.group(1))
    return marked


def test_live_digest_tests_declare_integration_marker():
    path = (
        Path(__file__).resolve().parents[1]
        / "integration"
        / "test_object_census.py"
    )
    text = path.read_text(encoding="utf-8")
    marked = _functions_with_integration_marker(text)
    missing = sorted(_INTEGRATION_DIGEST_TESTS - marked)
    assert not missing, (
        "Add @pytest.mark.integration to live digest tests: " + ", ".join(missing)
    )


def test_t078_assert_helper_skips_on_absent_not_fail():
    path = (
        Path(__file__).resolve().parents[1]
        / "integration"
        / "test_object_census.py"
    )
    text = path.read_text(encoding="utf-8")
    assert "_t078_skip_if_fwdata_absent" in text
    assert "_t078_assert_fwdata_status" in text