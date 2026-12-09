"""
Tests for QasePytestPlugin edge cases and error scenarios.

Covers marker parsing (qase_id, qase_title, qase_fields, qase_author,
qase_muted, qase_project_id), graceful fallback behavior, and
singleton lifecycle.
"""

import json
import os

import pytest
from unittest.mock import MagicMock, PropertyMock, patch, call

from qase.pytest.plugin import (
    QasePytestPlugin,
    QasePytestPluginSingleton,
    PluginNotInitializedException,
)


def make_mock_item(
    markers=None,
    nodeid="tests/test_example.py::test_func",
    originalname="test_func",
):
    """Create a mock pytest item with configurable markers."""
    item = MagicMock()
    item.nodeid = nodeid
    item.originalname = originalname

    def get_closest_marker(name):
        if markers and name in markers:
            return markers[name]
        return None

    item.get_closest_marker = MagicMock(side_effect=get_closest_marker)
    item.iter_markers = MagicMock(
        return_value=iter(markers.values() if markers else [])
    )

    # Simulate item without callspec (no parametrize)
    type(item).callspec = PropertyMock(side_effect=AttributeError)
    item._grouped_params = []

    return item


def make_marker(**kwargs):
    """Create a mock pytest marker with given kwargs."""
    marker = MagicMock()
    marker.kwargs = kwargs
    return marker


def make_plugin():
    """Create a QasePytestPlugin with a mock reporter."""
    reporter = MagicMock()
    reporter.config = MagicMock()
    reporter.get_execution_plan.return_value = None
    return QasePytestPlugin(reporter=reporter)


class TestGetQaseIds:
    """Test get_qase_ids static method edge cases."""

    def test_returns_none_when_no_marker(self):
        item = make_mock_item()
        assert QasePytestPlugin.get_qase_ids(item) is None

    def test_returns_list_with_integer_id(self):
        marker = make_marker(id=42)
        item = make_mock_item(markers={"qase_id": marker})
        assert QasePytestPlugin.get_qase_ids(item) == [42]

    def test_returns_list_from_comma_separated_string(self):
        marker = make_marker(id="1,2,3")
        item = make_mock_item(markers={"qase_id": marker})
        assert QasePytestPlugin.get_qase_ids(item) == [1, 2, 3]

    def test_returns_none_when_id_kwarg_is_none(self):
        marker = make_marker(id=None)
        item = make_mock_item(markers={"qase_id": marker})
        assert QasePytestPlugin.get_qase_ids(item) is None

    def test_handles_string_with_spaces(self):
        marker = make_marker(id="10, 20, 30")
        item = make_mock_item(markers={"qase_id": marker})
        assert QasePytestPlugin.get_qase_ids(item) == [10, 20, 30]

    def test_raises_on_non_numeric_string(self):
        marker = make_marker(id="abc")
        item = make_mock_item(markers={"qase_id": marker})
        with pytest.raises(ValueError):
            QasePytestPlugin.get_qase_ids(item)


class TestGetTitle:
    """Test _get_title instance method edge cases."""

    def test_falls_back_to_originalname_when_no_marker(self):
        plugin = make_plugin()
        item = make_mock_item(originalname="my_test_func")
        assert plugin._get_title(item) == "my_test_func"

    def test_returns_marker_title(self):
        marker = make_marker(title="Custom Title")
        plugin = make_plugin()
        item = make_mock_item(markers={"qase_title": marker})
        assert plugin._get_title(item) == "Custom Title"

    def test_converts_non_string_title_to_str(self):
        marker = make_marker(title=12345)
        plugin = make_plugin()
        item = make_mock_item(markers={"qase_title": marker})
        assert plugin._get_title(item) == "12345"

    def test_falls_back_when_title_kwarg_is_none(self):
        marker = make_marker(title=None)
        plugin = make_plugin()
        item = make_mock_item(
            markers={"qase_title": marker}, originalname="fallback_name"
        )
        # title=None is falsy, so it falls back to originalname
        assert plugin._get_title(item) == "fallback_name"


class TestSetFields:
    """Test _set_fields instance method edge cases."""

    def test_no_crash_when_no_markers(self):
        plugin = make_plugin()
        item = make_mock_item()
        plugin.runtime.result = MagicMock()
        plugin._set_fields(item)
        # Should not raise -- silently skips missing markers

    def test_no_crash_when_qase_fields_has_no_kwargs(self):
        marker = MagicMock()
        marker.kwargs = {}
        plugin = make_plugin()
        item = make_mock_item(markers={"qase_fields": marker})
        plugin.runtime.result = MagicMock()
        # kwargs.get("fields") returns None, iterating None raises TypeError
        # which is caught by except (AttributeError, TypeError)
        plugin._set_fields(item)


class TestSetTestopsIds:
    """Test _set_testops_ids instance method edge cases."""

    def test_no_crash_when_no_markers(self):
        plugin = make_plugin()
        item = make_mock_item()
        # iter_markers returns empty iterator for any marker name
        item.iter_markers = MagicMock(return_value=iter([]))
        plugin.runtime.result = MagicMock()
        plugin._set_testops_ids(item)
        # Should not raise

    def test_no_crash_when_marker_kwargs_are_none(self):
        marker = MagicMock()
        marker.kwargs = {"project_code": None, "testops_ids": None}
        plugin = make_plugin()
        item = make_mock_item()
        item.iter_markers = MagicMock(return_value=iter([marker]))
        plugin.runtime.result = MagicMock()
        plugin._set_testops_ids(item)
        # project_code is None so condition fails -- no crash


class TestSetAuthor:
    """Test _set_author instance method edge cases."""

    def test_no_crash_when_no_marker(self):
        plugin = make_plugin()
        item = make_mock_item()
        plugin.runtime.result = MagicMock()
        plugin._set_author(item)
        # Should not raise


class TestSetMuted:
    """Test _set_muted instance method edge cases."""

    def test_no_crash_when_no_marker(self):
        plugin = make_plugin()
        item = make_mock_item()
        plugin.runtime.result = MagicMock()
        plugin._set_muted(item)
        # Should not raise


class TestQasePytestPluginSingleton:
    """Test singleton lifecycle and error handling."""

    def teardown_method(self):
        QasePytestPluginSingleton._instance = None

    def test_get_instance_raises_when_not_initialized(self):
        QasePytestPluginSingleton._instance = None
        with pytest.raises(PluginNotInitializedException, match="Init plugin first"):
            QasePytestPluginSingleton.get_instance()

    def test_init_creates_instance(self):
        reporter = MagicMock()
        reporter.config = MagicMock()
        reporter.get_execution_plan.return_value = None
        QasePytestPluginSingleton.init(reporter=reporter)
        instance = QasePytestPluginSingleton.get_instance()
        assert isinstance(instance, QasePytestPlugin)

    def test_init_does_not_replace_existing_instance(self):
        reporter1 = MagicMock()
        reporter1.config = MagicMock()
        reporter1.get_execution_plan.return_value = None
        QasePytestPluginSingleton.init(reporter=reporter1)
        first = QasePytestPluginSingleton.get_instance()

        reporter2 = MagicMock()
        reporter2.config = MagicMock()
        reporter2.get_execution_plan.return_value = None
        QasePytestPluginSingleton.init(reporter=reporter2)
        second = QasePytestPluginSingleton.get_instance()

        assert first is second


def make_report(failed=False, caplog="", capstdout="", capstderr="",
                longrepr=None, longreprtext="", skipped=False):
    """Create a mock pytest report."""
    report = MagicMock()
    report.failed = failed
    report.skipped = skipped
    report.passed = not failed and not skipped
    report.caplog = caplog
    report.capstdout = capstdout
    report.capstderr = capstderr
    report.longrepr = longrepr
    report.longreprtext = longreprtext
    return report


def make_call(when="call", excinfo=None):
    """Create a mock pytest CallInfo."""
    call_obj = MagicMock()
    call_obj.when = when
    call_obj.excinfo = excinfo
    return call_obj


def make_plugin_with_capture_logs(capture_logs=True):
    """Create a QasePytestPlugin with capture_logs configured."""
    plugin = make_plugin()
    plugin.reporter.config.framework.pytest.capture_logs = capture_logs
    plugin.ignore = False
    plugin.runtime.result = MagicMock()
    plugin.runtime.result.execution = MagicMock()
    plugin.runtime.result.execution.status = None
    return plugin


def run_makereport(plugin, item, call_obj, report):
    """Drive the pytest_runtest_makereport hookwrapper generator.

    pytest hookwrappers are generators that yield once.
    The yield expression returns a _Result wrapper whose .get_result()
    gives the actual report.  We simulate that here.
    """
    result_wrapper = MagicMock()
    result_wrapper.get_result.return_value = report

    gen = plugin.pytest_runtest_makereport(item, call_obj)
    next(gen)  # advance to yield
    try:
        gen.send(result_wrapper)  # send _Result back
    except StopIteration:
        pass


class TestAttachLogsOnSetupFailure:
    """Test that logs are attached when fixture setup fails."""

    def test_logs_attached_on_setup_failure(self):
        """When setup phase fails, logs must be attached."""
        plugin = make_plugin_with_capture_logs()
        excinfo = MagicMock()
        excinfo.typename = "RuntimeError"
        excinfo.exconly.return_value = "RuntimeError: fixture broke"
        report = make_report(
            failed=True,
            caplog="fixture log output",
            capstdout="fixture stdout",
            capstderr="fixture stderr",
        )
        call_obj = make_call(when="setup", excinfo=excinfo)
        item = make_mock_item()

        with patch.object(plugin, '_attach_logs') as mock_attach:
            run_makereport(plugin, item, call_obj, report)
            mock_attach.assert_called_once_with(report)

    def test_logs_not_attached_on_setup_success(self):
        """When setup passes, logs must NOT be attached (avoids duplication with call phase)."""
        plugin = make_plugin_with_capture_logs()
        report = make_report(
            failed=False,
            caplog="some setup log",
            capstdout="some stdout",
        )
        call_obj = make_call(when="setup")
        item = make_mock_item()

        with patch.object(plugin, '_attach_logs') as mock_attach:
            run_makereport(plugin, item, call_obj, report)
            mock_attach.assert_not_called()

    def test_logs_still_attached_on_call_phase(self):
        """Normal call phase log attachment must be preserved."""
        plugin = make_plugin_with_capture_logs()
        report = make_report(
            failed=True,
            caplog="test log",
            capstdout="test stdout",
        )
        excinfo = MagicMock()
        excinfo.typename = "AssertionError"
        excinfo.exconly.return_value = "AssertionError: expected X"
        call_obj = make_call(when="call", excinfo=excinfo)
        item = make_mock_item()

        with patch.object(plugin, '_attach_logs') as mock_attach:
            run_makereport(plugin, item, call_obj, report)
            mock_attach.assert_called_once_with(report)

    def test_logs_not_attached_when_capture_logs_disabled(self):
        """When capture_logs is off, no logs attached regardless of phase."""
        plugin = make_plugin_with_capture_logs(capture_logs=False)
        excinfo = MagicMock()
        excinfo.typename = "RuntimeError"
        excinfo.exconly.return_value = "RuntimeError: fixture broke"
        report = make_report(failed=True, caplog="some log")
        call_obj = make_call(when="setup", excinfo=excinfo)
        item = make_mock_item()

        with patch.object(plugin, '_attach_logs') as mock_attach:
            run_makereport(plugin, item, call_obj, report)
            mock_attach.assert_not_called()


class TestFailureStatusFromPhase:
    """Failure status is derived from call.when, not the exception type (#511)."""

    def test_call_phase_assertion_error_is_failed(self):
        plugin = make_plugin_with_capture_logs(capture_logs=False)
        excinfo = MagicMock()
        excinfo.typename = "AssertionError"
        excinfo.exconly.return_value = "AssertionError: expected X"
        report = make_report(failed=True)
        call_obj = make_call(when="call", excinfo=excinfo)
        item = make_mock_item()

        run_makereport(plugin, item, call_obj, report)

        assert plugin.runtime.result.execution.status == 'failed'

    def test_call_phase_custom_exception_is_failed(self):
        """A non-AssertionError raised in the call phase is still a real test failure."""
        plugin = make_plugin_with_capture_logs(capture_logs=False)
        excinfo = MagicMock()
        excinfo.typename = "MyTimeoutError"
        excinfo.exconly.return_value = "MyTimeoutError: cluster never became Ready"
        report = make_report(failed=True)
        call_obj = make_call(when="call", excinfo=excinfo)
        item = make_mock_item()

        run_makereport(plugin, item, call_obj, report)

        assert plugin.runtime.result.execution.status == 'failed'

    def test_call_phase_pytest_fail_is_failed(self):
        """pytest.fail() raises Failed, not AssertionError, but is still a call-phase failure."""
        plugin = make_plugin_with_capture_logs(capture_logs=False)
        excinfo = MagicMock()
        excinfo.typename = "Failed"
        excinfo.exconly.return_value = "Failed: explicit pytest.fail"
        report = make_report(failed=True)
        call_obj = make_call(when="call", excinfo=excinfo)
        item = make_mock_item()

        run_makereport(plugin, item, call_obj, report)

        assert plugin.runtime.result.execution.status == 'failed'

    def test_setup_phase_assertion_error_is_invalid(self):
        """An assert inside a fixture is a broken setup, not a test failure."""
        plugin = make_plugin_with_capture_logs(capture_logs=False)
        excinfo = MagicMock()
        excinfo.typename = "AssertionError"
        excinfo.exconly.return_value = "AssertionError: bad fixture"
        report = make_report(failed=True)
        call_obj = make_call(when="setup", excinfo=excinfo)
        item = make_mock_item()

        run_makereport(plugin, item, call_obj, report)

        assert plugin.runtime.result.execution.status == 'invalid'

    def test_setup_phase_custom_exception_is_invalid(self):
        plugin = make_plugin_with_capture_logs(capture_logs=False)
        excinfo = MagicMock()
        excinfo.typename = "RuntimeError"
        excinfo.exconly.return_value = "RuntimeError: fixture broke"
        report = make_report(failed=True)
        call_obj = make_call(when="setup", excinfo=excinfo)
        item = make_mock_item()

        run_makereport(plugin, item, call_obj, report)

        assert plugin.runtime.result.execution.status == 'invalid'

    def test_teardown_failure_after_pass_is_invalid(self):
        """A test that passes but whose teardown raises must not be reported as passed."""
        plugin = make_plugin_with_capture_logs(capture_logs=False)
        plugin.runtime.result.execution.status = 'passed'
        excinfo = MagicMock()
        excinfo.typename = "RuntimeError"
        excinfo.exconly.return_value = "RuntimeError: cleanup never finished"
        report = make_report(failed=True)
        call_obj = make_call(when="teardown", excinfo=excinfo)
        item = make_mock_item()

        run_makereport(plugin, item, call_obj, report)

        assert plugin.runtime.result.execution.status == 'invalid'

    def test_teardown_success_does_not_touch_existing_status(self):
        """A passing teardown must not touch a status already set by the call phase."""
        plugin = make_plugin_with_capture_logs(capture_logs=False)
        plugin.runtime.result.execution.status = 'passed'
        report = make_report(failed=False)
        call_obj = make_call(when="teardown")
        item = make_mock_item()

        run_makereport(plugin, item, call_obj, report)

        assert plugin.runtime.result.execution.status == 'passed'

    def test_teardown_failure_after_call_failure_keeps_original_status_and_message(self):
        """A broken teardown must never downgrade or overwrite an existing call-phase failure."""
        plugin = make_plugin_with_capture_logs(capture_logs=False)
        plugin.runtime.result.execution.status = 'failed'
        plugin.runtime.result.execution.stacktrace = 'original call-phase stacktrace'
        item = make_mock_item()

        excinfo = MagicMock()
        excinfo.exconly.return_value = "RuntimeError: cleanup never finished"
        report = make_report(
            failed=True, longrepr=MagicMock(), longreprtext="teardown stacktrace")
        call_obj = make_call(when="teardown", excinfo=excinfo)

        run_makereport(plugin, item, call_obj, report)

        assert plugin.runtime.result.execution.status == 'failed'
        assert plugin.runtime.result.execution.stacktrace == 'original call-phase stacktrace'
        plugin.runtime.result.add_message.assert_not_called()


class TestXdistRunIdRoundtrip:
    """xdist controller -> worker handoff of run_id via lock file.

    Regression for testops_multi + xdist where the worker crashed with
    ``set_run_id() missing 1 required positional argument`` because the
    controller wrote ``str(dict)`` into the lock file.
    """

    @pytest.fixture
    def isolated_lock_file(self, tmp_path, monkeypatch):
        """Redirect meta_run_file to a tmp path so tests don't touch repo CWD."""
        lock_path = tmp_path / "src.run"
        monkeypatch.setattr(QasePytestPlugin, "meta_run_file", str(lock_path))
        monkeypatch.chdir(tmp_path)  # FileLock writes qase.lock in cwd
        return lock_path

    def test_controller_writes_dict_run_id_as_json(self, isolated_lock_file):
        plugin = make_plugin()
        plugin.reporter.start_run.return_value = {"DW": 1553, "PROJ2": 42}

        with patch("qase.pytest.plugin.is_xdist_controller", return_value=True):
            plugin.pytest_sessionstart(session=MagicMock())

        contents = isolated_lock_file.read_text()
        assert json.loads(contents) == {"DW": 1553, "PROJ2": 42}

    def test_controller_writes_scalar_run_id_as_json(self, isolated_lock_file):
        """Single-project mode still produces a parseable scalar lock file."""
        plugin = make_plugin()
        plugin.reporter.start_run.return_value = 1553

        with patch("qase.pytest.plugin.is_xdist_controller", return_value=True):
            plugin.pytest_sessionstart(session=MagicMock())

        assert json.loads(isolated_lock_file.read_text()) == 1553

    def test_worker_loads_dict_run_id_and_seeds_reporter(self, isolated_lock_file):
        """Worker reads dict lock file and forwards the dict to the reporter."""
        isolated_lock_file.write_text(json.dumps({"DW": 1553, "PROJ2": 42}))
        plugin = make_plugin()

        plugin.load_run_from_lock()

        assert plugin.run_id == {"DW": 1553, "PROJ2": 42}
        plugin.reporter.set_run_id.assert_called_once_with({"DW": 1553, "PROJ2": 42})

    def test_worker_loads_scalar_run_id_as_string(self, isolated_lock_file):
        """Single-project workers receive the run_id as a string (legacy contract)."""
        isolated_lock_file.write_text(json.dumps(1553))
        plugin = make_plugin()

        plugin.load_run_from_lock()

        assert plugin.run_id == "1553"
        plugin.reporter.set_run_id.assert_called_once_with("1553")

    def test_worker_tolerates_legacy_non_json_lock_file(self, isolated_lock_file):
        """A pre-existing plain numeric lock file (legacy format) still loads."""
        isolated_lock_file.write_text("1553")
        plugin = make_plugin()

        plugin.load_run_from_lock()

        assert plugin.run_id == "1553"
        plugin.reporter.set_run_id.assert_called_once_with("1553")


class TestXdistSharedRunWithoutRun:
    """Report mode has no run to share; the workers must not prepare the report again."""

    @pytest.fixture
    def isolated_lock_file(self, tmp_path, monkeypatch):
        lock_path = tmp_path / "src.run"
        monkeypatch.setattr(QasePytestPlugin, "meta_run_file", str(lock_path))
        monkeypatch.chdir(tmp_path)
        return lock_path

    def test_controller_writes_the_file_without_a_run(self, isolated_lock_file):
        plugin = make_plugin()
        plugin.reporter.start_run.return_value = None

        with patch("qase.pytest.plugin.is_xdist_controller", return_value=True):
            plugin.pytest_sessionstart(session=MagicMock())

        assert json.loads(isolated_lock_file.read_text()) is None

    def test_worker_does_not_restart_a_local_report(self, isolated_lock_file):
        from qase.commons.reporters import QaseReport
        isolated_lock_file.write_text("null")
        plugin = make_plugin()
        plugin.reporter.reporter = MagicMock(spec=QaseReport)

        plugin.load_run_from_lock()

        plugin.reporter.start_run.assert_not_called()
        plugin.reporter.set_run_id.assert_not_called()

    def test_worker_starts_its_own_run_when_the_controller_has_none(self, isolated_lock_file):
        isolated_lock_file.write_text("null")
        plugin = make_plugin()

        plugin.load_run_from_lock()

        plugin.reporter.start_run.assert_called_once()


class TestXdistUndeliveredResults:
    """The controller completes the run, so it has to learn what the workers lost."""

    def test_worker_reports_what_it_could_not_send(self):
        plugin = make_plugin()
        plugin.reporter.undelivered_results.return_value = {"A": 2}
        session = MagicMock()
        session.config.workeroutput = {}

        with patch("qase.pytest.plugin.is_xdist_controller", return_value=False):
            plugin.pytest_sessionfinish(session=session, exitstatus=0)

        assert session.config.workeroutput["qase_undelivered"] == {"A": 2}

    def test_controller_counts_what_a_worker_lost(self):
        plugin = make_plugin()
        node = MagicMock()
        node.workeroutput = {"qase_undelivered": 3}

        plugin.pytest_testnodedown(node=node, error=None)

        plugin.reporter.add_undelivered_results.assert_called_once_with(3)

    def test_controller_ignores_a_worker_without_losses(self):
        plugin = make_plugin()
        node = MagicMock()
        node.workeroutput = {"qase_undelivered": 0}

        plugin.pytest_testnodedown(node=node, error=None)

        plugin.reporter.add_undelivered_results.assert_not_called()


class TestSetTags:
    """Test _set_tags instance method."""

    def test_no_crash_when_no_markers(self):
        plugin = make_plugin()
        item = make_mock_item()
        item.iter_markers = MagicMock(return_value=iter([]))
        plugin.runtime.result = MagicMock()
        plugin._set_tags(item)

    def test_single_tags_marker(self):
        plugin = make_plugin()
        marker = make_marker(tags=("smoke", "regression"))
        item = make_mock_item()
        item.iter_markers = MagicMock(return_value=iter([marker]))
        plugin.runtime.result = MagicMock()
        plugin.runtime.result.tags = []
        plugin.runtime.result.add_tags = MagicMock()
        plugin._set_tags(item)
        plugin.runtime.result.add_tags.assert_called_once_with(["smoke", "regression"])

    def test_multiple_tags_markers_merge(self):
        plugin = make_plugin()
        marker1 = make_marker(tags=("smoke",))
        marker2 = make_marker(tags=("regression",))
        item = make_mock_item()
        item.iter_markers = MagicMock(return_value=iter([marker1, marker2]))
        plugin.runtime.result = MagicMock()
        plugin.runtime.result.tags = []
        plugin.runtime.result.add_tags = MagicMock()
        plugin._set_tags(item)
        plugin.runtime.result.add_tags.assert_called_once_with(["smoke", "regression"])
