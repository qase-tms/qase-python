"""pytest-xdist in report mode: every worker result ends up in one local report."""

import json

REPORT_DIR_NAME = "qase_report"


def test_every_worker_result_is_in_the_report(pytester):
    config = {
        "mode": "report",
        "fallback": "off",
        "report": {
            "driver": "local",
            "connection": {"path": str(pytester.path / REPORT_DIR_NAME), "format": "json"},
        },
    }
    (pytester.path / "qase.config.json").write_text(json.dumps(config))
    pytester.makepyfile(test_many="""
import pytest


@pytest.mark.parametrize("n", range(40))
def test_case(n):
    pass
""")

    result = pytester.runpytest_subprocess("-n", "4", "-p", "xdist")

    result.assert_outcomes(passed=40)
    run = json.loads((pytester.path / REPORT_DIR_NAME / "run.json").read_text())
    assert len(run["results"]) == 40
    assert not (pytester.path / "src.run").exists()
