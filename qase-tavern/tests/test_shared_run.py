"""
With qase-pytest active, qase-tavern reports Tavern tests through qase-pytest's
reporter into the same run and leaves the run lifecycle and other tests to it.
"""
import os
from unittest.mock import MagicMock

import pytest

from qase.tavern import conftest
from qase.tavern.plugin import QasePytestPlugin, QasePytestPluginSingleton


@pytest.fixture(autouse=True)
def _reset_singleton():
    # The installed plugin initialises the singleton for this very session.
    QasePytestPluginSingleton._instance = None
    yield
    QasePytestPluginSingleton._instance = None


def _config(qase_pytest=None):
    config = MagicMock()
    config.option.__dict__ = {}
    config.pluginmanager.get_plugin.side_effect = (
        lambda name: qase_pytest if name == "qase-pytest" else None
    )
    return config


def _tavern_item():
    item = MagicMock()
    item.spec = {"test_name": "Get user", "stages": []}
    item.fspath.basename = "test_user.tavern.yaml"
    return item


def _regular_item():
    item = MagicMock(spec=["nodeid", "fspath"])
    item.fspath.basename = "test_regular.py"
    return item


class TestConfigure:

    def test_reuses_qase_pytest_reporter(self):
        qase_pytest = MagicMock(delegates_tavern_items=True)
        config = _config(qase_pytest)

        conftest.pytest_configure(config)

        plugin = QasePytestPluginSingleton.get_instance()
        assert plugin.reporter is qase_pytest.reporter
        assert plugin.owns_run is False
        config.pluginmanager.register.assert_called_once_with(plugin, name="qase-tavern")

    def test_steps_aside_for_qase_pytest_that_reports_tavern_tests_itself(self):
        qase_pytest = MagicMock(spec=["reporter"])
        config = _config(qase_pytest)

        conftest.pytest_configure(config)

        config.pluginmanager.register.assert_not_called()
        assert QasePytestPluginSingleton._instance is None

    def test_runs_on_its_own_without_qase_pytest(self, monkeypatch):
        reporter = MagicMock()
        monkeypatch.setattr(conftest, "QaseCoreReporter", MagicMock(return_value=reporter))
        config = _config()

        conftest.pytest_configure(config)

        plugin = QasePytestPluginSingleton.get_instance()
        assert plugin.reporter is reporter
        assert plugin.owns_run is True


class TestSharedRun:

    def _plugin(self):
        return QasePytestPlugin(reporter=MagicMock(), owns_run=False)

    def test_does_not_start_or_complete_the_run(self):
        plugin = self._plugin()

        plugin.pytest_sessionstart(MagicMock())
        plugin.pytest_sessionfinish(MagicMock(), 0)

        plugin.reporter.start_run.assert_not_called()
        plugin.reporter.complete_worker.assert_not_called()
        plugin.reporter.complete_run.assert_not_called()

    def test_reports_tavern_item(self):
        plugin = self._plugin()

        plugin.pytest_runtest_protocol(_tavern_item())
        plugin.pytest_runtest_logfinish()

        plugin.reporter.add_result.assert_called_once()
        assert plugin.reporter.add_result.call_args[0][0].title == "Get user"

    def test_ignores_regular_item(self):
        plugin = self._plugin()

        plugin.pytest_runtest_protocol(_regular_item())
        plugin.pytest_runtest_logfinish()

        plugin.reporter.add_result.assert_not_called()

    def test_standalone_plugin_still_reports_regular_items(self):
        plugin = QasePytestPlugin(reporter=MagicMock())

        plugin.pytest_runtest_protocol(_regular_item())
        plugin.pytest_runtest_logfinish()

        plugin.reporter.add_result.assert_called_once()


class TestStandaloneUnderXdist:
    """Without qase-pytest, xdist workers report into the controller's run."""

    @pytest.fixture(autouse=True)
    def _cwd(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)

    def _session(self, controller, workeroutput=None):
        from unittest.mock import patch
        session = MagicMock()
        if workeroutput is not None:
            session.config.workeroutput = workeroutput
        return session, patch("qase.tavern.plugin.is_xdist_controller", return_value=controller)

    def test_workers_use_the_run_of_the_controller(self):
        controller = QasePytestPlugin(reporter=MagicMock())
        controller.reporter.start_run.return_value = {"A": 1}
        worker = QasePytestPlugin(reporter=MagicMock())

        session, as_controller = self._session(True)
        with as_controller:
            controller.pytest_sessionstart(session)
        session, as_worker = self._session(False)
        with as_worker:
            worker.pytest_sessionstart(session)

        worker.reporter.start_run.assert_not_called()
        worker.reporter.set_run_id.assert_called_once_with({"A": 1})

    def test_workers_do_not_restart_a_local_report(self):
        from qase.commons.reporters import QaseReport
        controller = QasePytestPlugin(reporter=MagicMock())
        controller.reporter.start_run.return_value = None
        worker = QasePytestPlugin(reporter=MagicMock())
        worker.reporter.reporter = MagicMock(spec=QaseReport)

        session, as_controller = self._session(True)
        with as_controller:
            controller.pytest_sessionstart(session)
        session, as_worker = self._session(False)
        with as_worker:
            worker.pytest_sessionstart(session)

        worker.reporter.start_run.assert_not_called()

    def test_only_the_controller_completes_the_run(self):
        # The controller removes its run file only after every worker is done.
        with open(QasePytestPlugin.run_file, "w") as run_file:
            run_file.write("1")
        worker = QasePytestPlugin(reporter=MagicMock())
        worker.reporter.undelivered_results.return_value = 2
        session, as_worker = self._session(False, workeroutput={})
        with as_worker:
            worker.pytest_sessionfinish(session, 0)

        worker.reporter.complete_worker.assert_called_once()
        worker.reporter.complete_run.assert_not_called()
        assert session.config.workeroutput["qase_undelivered"] == 2

    def test_the_controller_counts_what_a_worker_lost(self):
        controller = QasePytestPlugin(reporter=MagicMock())
        node = MagicMock()
        node.workeroutput = {"qase_undelivered": {"A": 1}}

        controller.pytest_testnodedown(node=node, error=None)

        controller.reporter.add_undelivered_results.assert_called_once_with({"A": 1})

    def test_a_run_without_n_completes_its_own_run(self):
        plugin = QasePytestPlugin(reporter=MagicMock())
        session, as_worker = self._session(False)
        with as_worker:
            plugin.pytest_sessionstart(session)
            plugin.pytest_sessionfinish(session, 0)

        plugin.reporter.start_run.assert_called_once()
        plugin.reporter.complete_run.assert_called_once()

    def test_the_controller_completes_the_run_after_the_workers(self):
        controller = QasePytestPlugin(reporter=MagicMock())
        controller.reporter.start_run.return_value = 5
        session, as_controller = self._session(True)
        with as_controller:
            controller.pytest_sessionstart(session)
            controller.pytest_sessionfinish(session, 0)

        controller.reporter.complete_run.assert_called_once()
        assert not os.path.exists(QasePytestPlugin.run_file)
