"""
Tests for behave formatter and utils error scenarios and edge cases.

Covers tag parsing errors (malformed qase.id, missing colon, invalid JSON),
multi-project tags, step status mapping, and scenario field handling.

These tests complement test_utils.py which covers happy paths.
"""

import os
import tempfile
import pytest
from unittest.mock import MagicMock, patch
from qase.commons.models.step import StepType
from qase.behave.utils import parse_scenario, parse_step, filter_scenarios
from qase.behave.formatter import QaseFormatter


@pytest.fixture
def mock_scenario():
    def _mock(
        tags, filename="path/to/scenario.feature", name="Scenario Name", row=None
    ):
        scenario = MagicMock()
        scenario.tags = tags
        scenario.filename = filename
        scenario.name = name
        scenario._row = row
        return scenario

    return _mock


class TestTagParsingErrors:
    """A malformed qase tag is skipped; it must not abort the behave run."""

    @pytest.mark.parametrize("tag", [
        "qase.id:abc", "qase.id", "qase.id:", "qase.id:7,x", "qase.id.1", "qase.tags",
        "qase.suite", "qase.project_id.P:1,x",
    ])
    def test_malformed_tag_is_ignored(self, mock_scenario, tag):
        scenario = mock_scenario(tags=[tag, "qase.fields:{\"severity\":\"major\"}"])

        result = parse_scenario(scenario)

        assert result.testops_ids is None
        assert result.testops_project_mapping in (None, {})
        assert result.fields == {"severity": "major"}

    def test_malformed_tag_is_logged(self, mock_scenario):
        logger = MagicMock()

        parse_scenario(mock_scenario(tags=["qase.id:abc"]), logger=logger)

        logger.log.assert_called_once()
        assert "qase.id:abc" in logger.log.call_args[0][0]

    def test_trailing_comma_in_ids_is_accepted(self, mock_scenario):
        result = parse_scenario(mock_scenario(tags=["qase.id:7,"]))

        assert result.testops_ids == [7]

    def test_similar_tag_name_is_not_an_id(self, mock_scenario):
        result = parse_scenario(mock_scenario(tags=["qase.identifier:x"]))

        assert result.testops_ids is None

    def test_suite_name_may_contain_colon(self, mock_scenario):
        result = parse_scenario(mock_scenario(tags=["qase.suite:API: v2||Users"]))

        assert [s.title for s in result.relations.suite.data] == ["API: v2", "Users"]

    def test_invalid_json_in_fields_returns_empty_dict(self, mock_scenario):
        """qase.fields:not-json should produce empty fields dict."""
        scenario = mock_scenario(tags=["qase.fields:not-json"])
        result = parse_scenario(scenario)
        assert result.fields == {}


class TestMultiProjectTags:
    """Test multi-project tag parsing via parse_scenario."""

    def test_single_project_id_tag(self, mock_scenario):
        """qase.project_id.PROJ1:1,2 should set testops_project_mapping."""
        scenario = mock_scenario(tags=["qase.project_id.PROJ1:1,2"])
        result = parse_scenario(scenario)
        # In multi-project mode, testops_ids should be None (not set directly)
        assert result.testops_ids is None
        # Project mapping should be set
        assert result.testops_project_mapping is not None

    def test_multiple_project_id_tags(self, mock_scenario):
        """Multiple project_id tags should create separate mappings."""
        scenario = mock_scenario(
            tags=["qase.project_id.PROJ1:1,2", "qase.project_id.PROJ2:3,4"]
        )
        result = parse_scenario(scenario)
        assert result.testops_ids is None
        assert result.testops_project_mapping is not None


class TestStepParsing:
    """Test parse_step status mapping edge cases."""

    def test_undefined_status_maps_to_failed(self):
        """Step with status 'undefined' is a failed step; Qase rejects 'invalid' for steps."""
        step = MagicMock()
        step.keyword = "When"
        step.name = "an undefined step"
        step.line = 5
        step.status.name = "undefined"
        step.duration = 0.0

        qase_step = parse_step(step)
        assert qase_step.execution.status == "failed"

    def test_pending_status_maps_to_skipped(self):
        """Step with status 'pending' should map to 'skipped'."""
        step = MagicMock()
        step.keyword = "Then"
        step.name = "a pending step"
        step.line = 8
        step.status.name = "pending"
        step.duration = 0.0

        qase_step = parse_step(step)
        assert qase_step.execution.status == "skipped"

    def test_failed_status_maps_to_failed(self):
        """Step with status 'failed' should map to 'failed'."""
        step = MagicMock()
        step.keyword = "Then"
        step.name = "a failed step"
        step.line = 12
        step.status.name = "failed"
        step.duration = 1.5

        qase_step = parse_step(step)
        assert qase_step.execution.status == "failed"

    def test_unknown_status_maps_to_skipped(self):
        """An unknown status falls back to 'skipped' via dict.get default."""
        step = MagicMock()
        step.keyword = "Given"
        step.name = "unknown status step"
        step.line = 1
        step.status.name = "some_unknown_status"
        step.duration = 0.0

        qase_step = parse_step(step)
        assert qase_step.execution.status == "skipped"


class TestScenarioFieldHandling:
    """Test scenario-level field parsing in parse_scenario."""

    def test_ignore_tag_sets_ignore_true(self, mock_scenario):
        """qase.ignore tag should set ignore=True on result."""
        scenario = mock_scenario(tags=["qase.ignore"])
        result = parse_scenario(scenario)
        assert result.ignore is True

    def test_suite_tag_with_double_pipe_separator(self, mock_scenario):
        """qase.suite:a||b||c should create 3 suite entries."""
        scenario = mock_scenario(tags=["qase.suite:a||b||c"])
        result = parse_scenario(scenario)
        suite_titles = [s.title for s in result.relations.suite.data]
        assert suite_titles == ["a", "b", "c"]

    def test_no_qase_id_tag_returns_none_testops_ids(self, mock_scenario):
        """Scenario without qase.id tag should have testops_ids=None."""
        scenario = mock_scenario(tags=[])
        result = parse_scenario(scenario)
        assert result.testops_ids is None


class TestFilterScenarios:
    """Test filter_scenarios edge cases."""

    def test_returns_all_scenarios_when_case_ids_empty(self, mock_scenario):
        """Empty case_ids should return all scenarios unfiltered."""
        scenarios = [
            mock_scenario(["qase.id:1"]),
            mock_scenario(["qase.id:2"]),
        ]
        result = filter_scenarios([], scenarios)
        assert result == scenarios

    def test_filters_correctly_by_matching_ids(self, mock_scenario):
        """Only scenarios with matching IDs should be returned."""
        scenarios = [
            mock_scenario(["qase.id:10"]),
            mock_scenario(["qase.id:20"]),
            mock_scenario(["qase.id:30"]),
        ]
        result = filter_scenarios([10, 30], scenarios)
        assert len(result) == 2
        assert result[0].tags == ["qase.id:10"]
        assert result[1].tags == ["qase.id:30"]


class TestBehaveXPostExecution:
    """Test launch_json_formatter (BehaveX post-execution mode)."""

    def test_init_without_args(self):
        """QaseFormatter() with no args should not crash."""
        formatter = QaseFormatter()
        assert formatter._behavex_mode is True
        assert formatter.reporter is None

    def test_launch_json_formatter_processes_features(self):
        """launch_json_formatter should create run, process scenarios, complete run."""
        formatter = QaseFormatter()
        mock_reporter = MagicMock()
        mock_reporter.start_run.return_value = "123"

        json_data = {
            "features": [{
                "name": "Login",
                "filename": "features/login.feature",
                "scenarios": [{
                    "name": "Valid login",
                    "status": "passed",
                    "duration": 1.0,
                    "tags": ["qase.id:1"],
                    "filename": "features/login.feature",
                    "line": 5,
                    "steps": [{
                        "step_type": "given",
                        "name": "a user",
                        "status": "passed",
                        "duration": 0.5,
                        "line": 6,
                    }],
                    "background": {"steps": []},
                }],
            }],
        }

        with patch('qase.behave.formatter.QaseCoreReporter', return_value=mock_reporter), \
             patch('qase.behave.formatter.ConfigManager'):
            formatter.launch_json_formatter(json_data)

        mock_reporter.start_run.assert_called_once()
        mock_reporter.add_result.assert_called_once()
        mock_reporter.complete_worker.assert_called_once()
        mock_reporter.complete_run.assert_called_once()

    def test_launch_json_formatter_skips_ignored_scenarios(self):
        """Scenarios with qase.ignore tag should not be reported."""
        formatter = QaseFormatter()
        mock_reporter = MagicMock()
        mock_reporter.start_run.return_value = "123"

        json_data = {
            "features": [{
                "name": "Feature",
                "filename": "features/f.feature",
                "scenarios": [{
                    "name": "Ignored",
                    "status": "passed",
                    "duration": 0.1,
                    "tags": ["qase.ignore"],
                    "filename": "features/f.feature",
                    "line": 1,
                    "steps": [],
                    "background": {"steps": []},
                }],
            }],
        }

        with patch('qase.behave.formatter.QaseCoreReporter', return_value=mock_reporter), \
             patch('qase.behave.formatter.ConfigManager'):
            formatter.launch_json_formatter(json_data)

        mock_reporter.add_result.assert_not_called()

    def test_launch_json_formatter_with_existing_lock_file(self):
        """If lock file exists (workers already sent results), just complete the run."""
        formatter = QaseFormatter()
        mock_reporter = MagicMock()

        with tempfile.NamedTemporaryFile(mode='w', suffix='_run_id', delete=False) as f:
            f.write("456")
            lock_path = f.name

        try:
            formatter._run_id_file = lock_path
            formatter._lock_file = lock_path + ".lock"

            with patch('qase.behave.formatter.QaseCoreReporter', return_value=mock_reporter), \
                 patch('qase.behave.formatter.ConfigManager'):
                formatter.launch_json_formatter({"features": []})

            mock_reporter.set_run_id.assert_called_once_with("456")
            mock_reporter.start_run.assert_not_called()
            mock_reporter.complete_run.assert_called_once()
        finally:
            if os.path.exists(lock_path):
                os.remove(lock_path)

    def test_launch_json_formatter_survives_null_background(self):
        """Real BehaveX reports often carry ``"background": null`` for
        scenarios without a background — ``.get('background', {})`` would
        return None and the next ``.get('steps')`` would raise."""
        formatter = QaseFormatter()
        mock_reporter = MagicMock()
        mock_reporter.start_run.return_value = "1"

        json_data = {
            "features": [{
                "name": "F", "filename": "f.feature",
                "scenarios": [{
                    "name": "X", "status": "passed", "duration": 0.0,
                    "tags": [], "filename": "f.feature", "line": 1,
                    "steps": [],
                    "background": None,
                }],
            }],
        }

        with patch('qase.behave.formatter.QaseCoreReporter', return_value=mock_reporter), \
             patch('qase.behave.formatter.ConfigManager'):
            formatter.launch_json_formatter(json_data)

        mock_reporter.add_result.assert_called_once()


class TestComputeTimeOffset:
    """``_compute_time_offset`` shifts the whole BehaveX timeline so the
    earliest scenario lands at ~"now", preserving relative timing."""

    def test_no_scenarios_returns_zero(self):
        offset = QaseFormatter._compute_time_offset({"features": []})
        assert offset == 0.0

    def test_scenarios_without_start_returns_zero(self):
        json_data = {"features": [{"scenarios": [{"name": "x"}]}]}
        assert QaseFormatter._compute_time_offset(json_data) == 0.0

    def test_offset_lands_earliest_near_now(self):
        from qase.commons.utils import QaseUtils
        before = QaseUtils.get_real_time()
        json_data = {"features": [{"scenarios": [
            {"name": "later",   "start": 1_000_500},  # 1000.5 s
            {"name": "earlier", "start": 1_000_000},  # 1000.0 s  ← earliest
            {"name": "latest",  "start": 1_000_800},
        ]}]}

        offset = QaseFormatter._compute_time_offset(json_data)
        after = QaseUtils.get_real_time()

        # Earliest BehaveX ts (1000.0 s) + offset ≈ now → offset ≈ now - 1000.0.
        # Allow for the small wall-clock window in this test.
        assert before - 1000.0 <= offset <= after - 1000.0


class TestFormatterStepCallback:
    """``formatter.step()`` is behave's only "right before this step runs"
    hook from a formatter's perspective. Capturing the wall-clock at that
    instant and passing it to parse_step is what prevents after_step hook
    latency from leaking into the next step's absolute start_time.
    """

    def _make_formatter(self):
        formatter = QaseFormatter()
        formatter._behavex_mode = False  # exercise the standard path
        formatter.reporter = MagicMock()
        formatter._QaseFormatter__current_scenario = MagicMock()
        formatter._QaseFormatter__current_scenario.ignore = False
        formatter._QaseFormatter__current_scenario.steps = []
        return formatter

    def test_step_stores_start_time(self):
        formatter = self._make_formatter()
        formatter._QaseFormatter__current_step_start = None

        formatter.step(MagicMock())

        assert formatter._QaseFormatter__current_step_start is not None
        assert formatter._QaseFormatter__current_step_start > 0

    def test_result_passes_stored_start_to_parse_step(self):
        formatter = self._make_formatter()
        formatter._QaseFormatter__current_step_start = 12345.6

        captured = {}

        def fake_parse_step(step, start_time=None):
            captured['start_time'] = start_time
            qstep = MagicMock()
            qstep.execution.status = 'passed'
            return qstep

        step_result = MagicMock()
        step_result.error_message = None

        with patch('qase.behave.formatter.parse_step', side_effect=fake_parse_step):
            formatter.result(step_result)

        assert captured['start_time'] == 12345.6
        # And the slot is cleared so a subsequent step doesn't reuse it.
        assert formatter._QaseFormatter__current_step_start is None

    def test_scenario_resets_step_start(self):
        """When a new scenario begins, any leftover step-start from the
        previous scenario must be discarded so it can't leak across."""
        formatter = self._make_formatter()
        formatter._QaseFormatter__current_step_start = 42.0
        formatter._QaseFormatter__current_scenario = None  # no prior scenario to flush

        with patch('qase.behave.formatter.parse_scenario', return_value=MagicMock(ignore=False)):
            formatter.scenario(MagicMock())

        assert formatter._QaseFormatter__current_step_start is None


class TestStepFailureStatusFromHookFailed:
    """A step's failed-vs-invalid status is derived from ``hook_failed``, not
    from matching keywords against the error text (#511)."""

    def _make_formatter(self):
        formatter = QaseFormatter()
        formatter._behavex_mode = False
        formatter.reporter = MagicMock()
        formatter._QaseFormatter__current_scenario = MagicMock()
        formatter._QaseFormatter__current_scenario.ignore = False
        formatter._QaseFormatter__current_scenario.steps = []
        return formatter

    @staticmethod
    def _make_step(status="failed", hook_failed=False, error_message="boom"):
        step = MagicMock()
        step.keyword = "Then"
        step.name = "a step"
        step.line = 1
        step.status.name = status
        step.duration = 0.1
        step.hook_failed = hook_failed
        step.error_message = error_message
        return step

    def test_assertion_failure_in_step_body_is_failed(self):
        """behave's own error text is 'Assertion Failed: ...' (capital A) --
        the old lowercase keyword match never matched this."""
        formatter = self._make_formatter()
        step = self._make_step(
            status="failed", hook_failed=False,
            error_message="Assertion Failed: expected X")

        formatter.result(step)

        formatter._QaseFormatter__current_scenario.execution.set_status.assert_called_with('failed')

    def test_custom_exception_in_step_body_is_failed(self):
        formatter = self._make_formatter()
        step = self._make_step(
            status="failed", hook_failed=False,
            error_message="cluster never became Ready within 900s")

        formatter.result(step)

        formatter._QaseFormatter__current_scenario.execution.set_status.assert_called_with('failed')

    def test_before_or_after_step_hook_failure_is_invalid(self):
        formatter = self._make_formatter()
        step = self._make_step(
            status="failed", hook_failed=True,
            error_message="before_step hook exploded")

        formatter.result(step)

        formatter._QaseFormatter__current_scenario.execution.set_status.assert_called_with('invalid')
        assert formatter._QaseFormatter__current_scenario.steps[0].execution.status == 'failed'

    def test_undefined_step_makes_scenario_invalid(self):
        """behave fails a scenario with an undefined step; it is a broken
        test, not a skipped one."""
        formatter = self._make_formatter()
        step = self._make_step(status="undefined", hook_failed=False, error_message=None)

        formatter.result(step)

        formatter._QaseFormatter__current_scenario.execution.set_status.assert_called_with('invalid')
        assert formatter._QaseFormatter__current_scenario.steps[0].execution.status == 'failed'

    def test_skipped_step_status_passes_through(self):
        formatter = self._make_formatter()
        step = self._make_step(status="skipped", hook_failed=False, error_message=None)

        formatter.result(step)

        formatter._QaseFormatter__current_scenario.execution.set_status.assert_called_with('skipped')


class TestScenarioHookFailure:
    """before_scenario/after_scenario hook failures must not report a
    scenario as 'passed' just because result() was never called (#511)."""

    def _make_formatter(self):
        formatter = QaseFormatter()
        formatter._behavex_mode = False
        formatter.reporter = MagicMock()
        return formatter

    @staticmethod
    def _make_result(status="passed", ignore=False):
        from qase.commons.models import Result
        result = Result(title="s", signature="s")
        result.execution.set_status(status)
        result.ignore = ignore
        return result

    def test_before_scenario_hook_failure_is_invalid_not_passed(self):
        """No steps ran (before_scenario hook exploded), so the parsed
        scenario is still stuck on parse_scenario's optimistic 'passed'
        default -- it must not survive."""
        formatter = self._make_formatter()
        result = self._make_result(status="passed")
        raw_scenario = MagicMock(hook_failed=True)
        formatter._QaseFormatter__current_scenario = result
        formatter._QaseFormatter__current_raw_scenario = raw_scenario

        formatter._QaseFormatter__finalize_current_scenario()

        assert result.execution.status == "invalid"
        formatter.reporter.add_result.assert_called_once_with(result)

    def test_after_scenario_hook_failure_after_pass_is_invalid(self):
        formatter = self._make_formatter()
        result = self._make_result(status="passed")
        raw_scenario = MagicMock(hook_failed=True)
        formatter._QaseFormatter__current_scenario = result
        formatter._QaseFormatter__current_raw_scenario = raw_scenario

        formatter._QaseFormatter__finalize_current_scenario()

        assert result.execution.status == "invalid"

    def test_after_scenario_hook_failure_does_not_downgrade_a_real_failure(self):
        """A step already failed the scenario -- a later after_scenario hook
        failure must not overwrite that real failure with 'invalid'."""
        formatter = self._make_formatter()
        result = self._make_result(status="failed")
        raw_scenario = MagicMock(hook_failed=True)
        formatter._QaseFormatter__current_scenario = result
        formatter._QaseFormatter__current_raw_scenario = raw_scenario

        formatter._QaseFormatter__finalize_current_scenario()

        assert result.execution.status == "failed"

    def test_no_hook_failure_leaves_status_untouched(self):
        formatter = self._make_formatter()
        result = self._make_result(status="passed")
        raw_scenario = MagicMock(hook_failed=False)
        formatter._QaseFormatter__current_scenario = result
        formatter._QaseFormatter__current_raw_scenario = raw_scenario

        formatter._QaseFormatter__finalize_current_scenario()

        assert result.execution.status == "passed"

    def test_ignored_scenario_is_never_sent(self):
        formatter = self._make_formatter()
        result = self._make_result(status="passed", ignore=True)
        raw_scenario = MagicMock(hook_failed=True)
        formatter._QaseFormatter__current_scenario = result
        formatter._QaseFormatter__current_raw_scenario = raw_scenario

        formatter._QaseFormatter__finalize_current_scenario()

        formatter.reporter.add_result.assert_not_called()

    def test_eof_finalizes_a_hook_failed_scenario_too(self):
        formatter = self._make_formatter()
        result = self._make_result(status="passed")
        raw_scenario = MagicMock(hook_failed=True)
        formatter._QaseFormatter__current_scenario = result
        formatter._QaseFormatter__current_raw_scenario = raw_scenario

        formatter.eof()

        assert result.execution.status == "invalid"
        formatter.reporter.add_result.assert_called_once_with(result)


class TestBehaveXWorkerMode:
    """Test QaseFormatter in BehaveX worker mode (lock file coordination)."""

    def test_detects_behavex_worker(self):
        """Formatter detects BehaveX worker via worker_id in userdata."""
        mock_config = MagicMock()
        mock_config.userdata = {"worker_id": "0"}
        mock_reporter = MagicMock()
        mock_reporter.start_run.return_value = "789"

        with tempfile.TemporaryDirectory() as tmpdir:
            run_id_path = os.path.join(tmpdir, "qase_run_id")
            lock_path = os.path.join(tmpdir, "qase.lock")

            with patch('qase.behave.formatter.QaseCoreReporter', return_value=mock_reporter), \
                 patch.object(QaseFormatter, '_run_id_file', run_id_path), \
                 patch.object(QaseFormatter, '_lock_file', lock_path), \
                 patch('qase.behave.formatter.ConfigManager'):
                formatter = QaseFormatter(MagicMock(), mock_config)

            assert formatter._is_behavex_worker is True
            mock_reporter.start_run.assert_called_once()

    def test_worker_close_calls_complete_worker_not_complete_run(self):
        """In BehaveX worker mode, close() should call complete_worker() only."""
        formatter = QaseFormatter()
        formatter._behavex_mode = False
        formatter._is_behavex_worker = True
        formatter.reporter = MagicMock()
        formatter._QaseFormatter__current_scenario = None

        formatter.close()

        formatter.reporter.complete_worker.assert_called_once()
        formatter.reporter.complete_run.assert_not_called()


class TestSkippedScenario:
    """behave calls scenario() for a skipped scenario but never result(), so
    the parsed scenario keeps parse_scenario's 'passed' default."""

    def _finalize(self, raw_status, status="passed"):
        from qase.commons.models import Result
        formatter = QaseFormatter()
        formatter._behavex_mode = False
        formatter.reporter = MagicMock()
        result = Result(title="s", signature="s")
        result.execution.set_status(status)
        result.ignore = False
        raw = MagicMock(hook_failed=False)
        raw.status.name = raw_status
        formatter._QaseFormatter__current_scenario = result
        formatter._QaseFormatter__current_raw_scenario = raw

        formatter._QaseFormatter__finalize_current_scenario()

        return result

    @pytest.mark.parametrize("raw_status", ["skipped", "untested"])
    def test_skipped_scenario_is_skipped(self, raw_status):
        assert self._finalize(raw_status).execution.status == "skipped"

    def test_passed_scenario_stays_passed(self):
        assert self._finalize("passed").execution.status == "passed"

    def test_failed_scenario_is_not_overwritten(self):
        assert self._finalize("skipped", status="failed").execution.status == "failed"


class TestBehaveXSharedRunId:
    """Workers pass the run id through a file; multi-project mode needs a dict of ids."""

    def _start_worker(self, tmp_path, run_ids):
        config = MagicMock()
        config.userdata = {"worker_id": "0"}
        reporter = MagicMock()
        reporter.start_run.return_value = run_ids
        with patch('qase.behave.formatter.QaseCoreReporter', return_value=reporter), \
                patch.object(QaseFormatter, '_run_id_file', str(tmp_path / "run_id")), \
                patch.object(QaseFormatter, '_lock_file', str(tmp_path / "run.lock")), \
                patch('qase.behave.formatter.ConfigManager'):
            QaseFormatter(MagicMock(), config)
        return reporter

    def test_second_worker_gets_the_run_id_of_each_project(self, tmp_path):
        self._start_worker(tmp_path, {"A": 1, "B": 2})
        second = self._start_worker(tmp_path, None)

        second.start_run.assert_not_called()
        second.set_run_id.assert_called_once_with({"A": 1, "B": 2})

    def test_second_worker_gets_a_single_project_run_id_as_string(self, tmp_path):
        self._start_worker(tmp_path, 7)
        second = self._start_worker(tmp_path, None)

        second.set_run_id.assert_called_once_with("7")

    def test_no_run_id_is_not_passed_on(self, tmp_path):
        self._start_worker(tmp_path, None)
        second = self._start_worker(tmp_path, None)

        second.start_run.assert_not_called()
        second.set_run_id.assert_not_called()
