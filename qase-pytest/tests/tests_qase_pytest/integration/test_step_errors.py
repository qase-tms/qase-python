"""qase.step must not change what the test sees, and must record a real step status."""

import json

REPORT_DIR_NAME = "qase_report"


def _write_config(pytester):
    config = {
        "mode": "report",
        "fallback": "off",
        "report": {
            "driver": "local",
            "connection": {
                "path": str(pytester.path / REPORT_DIR_NAME),
                "format": "json",
            },
        },
    }
    (pytester.path / "qase.config.json").write_text(json.dumps(config))


def _results_by_title(pytester) -> dict:
    results_dir = pytester.path / REPORT_DIR_NAME / "results"
    out = {}
    for path in results_dir.glob("*.json"):
        with open(path) as fh:
            result = json.load(fh)
        out[result["title"]] = result
    return out


def _step_statuses(steps) -> list:
    out = []
    for step in steps:
        out.append((step["data"]["action"], step["execution"]["status"]))
        out.extend(_step_statuses(step.get("steps") or []))
    return out


def test_step_body_errors_reach_the_test_unchanged(pytester):
    _write_config(pytester)
    pytester.makepyfile(test_steps="""
import pytest
from qase.pytest import qase


def test_attribute_error():
    with qase.step("Read attribute"):
        None.missing


def test_attribute_error_in_decorated_step():
    @qase.step("Decorated")
    def inner():
        None.missing
    inner()


def test_value_error():
    with qase.step("Raise"):
        raise ValueError("boom")
""")

    result = pytester.runpytest_subprocess("-v")
    result.assert_outcomes(failed=3)
    result.stdout.fnmatch_lines(["*AttributeError*"])
    result.stdout.no_fnmatch_line("*generator didn't stop*")

    results = _results_by_title(pytester)
    plain = results["test_attribute_error"]["steps"]
    decorated = results["test_attribute_error_in_decorated_step"]["steps"]
    assert _step_statuses(plain) == [("Read attribute", "failed")]
    assert _step_statuses(decorated) == [("Decorated", "failed")]
    assert _step_statuses(results["test_value_error"]["steps"]) == [("Raise", "failed")]


def test_pytest_outcomes_inside_a_step_finish_it(pytester):
    _write_config(pytester)
    pytester.makepyfile(test_outcomes="""
import pytest
from qase.pytest import qase


def test_fail_in_step():
    with qase.step("Outer"):
        with qase.step("Inner"):
            pytest.fail("explicit failure")


def test_skip_in_step():
    with qase.step("Check precondition"):
        pytest.skip("not today")


def test_steps_after_a_caught_failure():
    try:
        with qase.step("Failing"):
            pytest.fail("caught")
    except pytest.fail.Exception:
        pass
    with qase.step("Next"):
        pass
""")

    result = pytester.runpytest_subprocess("-v")
    result.assert_outcomes(passed=1, failed=1, skipped=1)

    results = _results_by_title(pytester)
    assert _step_statuses(results["test_fail_in_step"]["steps"]) == [
        ("Outer", "failed"),
        ("Inner", "failed"),
    ]
    assert _step_statuses(results["test_skip_in_step"]["steps"]) == [
        ("Check precondition", "skipped"),
    ]
    # "Next" is a sibling, not a child: the failed step was popped off the stack.
    steps = results["test_steps_after_a_caught_failure"]["steps"]
    assert [s["data"]["action"] for s in steps] == ["Failing", "Next"]
    assert _step_statuses(steps) == [("Failing", "failed"), ("Next", "passed")]


def test_step_runs_body_when_reporter_is_off(pytester):
    pytester.makepyfile(test_off="""
from qase.pytest import qase


def test_off():
    with qase.step("Step"):
        value = 1
    assert value == 1


def test_off_error():
    with qase.step("Step"):
        None.missing
""")

    result = pytester.runpytest_subprocess("-v")
    result.assert_outcomes(passed=1, failed=1)
    result.stdout.fnmatch_lines(["*AttributeError*"])
    result.stdout.no_fnmatch_line("*generator didn't stop*")
