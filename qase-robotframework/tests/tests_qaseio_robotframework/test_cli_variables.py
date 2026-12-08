"""Robot `--variable QASE_*` values reach the reporter config."""

import json
import os
import subprocess
import sys

from qase.robotframework.listener import robot_cli_variables


def test_reads_every_variable_option_form():
    argv = [
        "--variable", "QASE_MODE:report",
        "-v", "QASE_TESTOPS_PROJECT:PROJ",
        "--variable=QASE_TESTOPS_API_HOST:eu.qase.io",
        "--variable", "OTHER:ignored",
        "--variable", "QASE_TESTOPS_RUN_TITLE:Nightly: smoke",
        "tests/",
    ]
    assert robot_cli_variables(argv) == {
        "QASE_MODE": "report",
        "QASE_TESTOPS_PROJECT": "PROJ",
        "QASE_TESTOPS_API_HOST": "eu.qase.io",
        "QASE_TESTOPS_RUN_TITLE": "Nightly: smoke",
    }


def test_ignores_options_without_a_value():
    assert robot_cli_variables(["--variable"]) == {}
    assert robot_cli_variables(["-v", "QASE_MODE"]) == {}


def test_robot_run_uses_variable_for_mode(tmp_path):
    (tmp_path / "suite.robot").write_text(
        "*** Test Cases ***\nPasses\n    Log    ok\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith("QASE_")}
    env["QASE_REPORT_CONNECTION_PATH"] = str(tmp_path / "report")

    subprocess.run(
        [sys.executable, "-m", "robot", "--listener", "qase.robotframework.Listener",
         "--variable", "QASE_MODE:report", "--output", "NONE", "--report", "NONE",
         "--log", "NONE", "suite.robot"],
        cwd=tmp_path, env=env, check=True, capture_output=True,
    )

    results = list((tmp_path / "report" / "results").glob("*.json"))
    assert len(results) == 1
    assert json.loads(results[0].read_text())["title"] == "Passes"
