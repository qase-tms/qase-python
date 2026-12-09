"""Results that parallel worker processes failed to send keep the shared run open."""

from unittest.mock import Mock

from qase.commons.models.config.qaseconfig import QaseConfig
from qase.commons.reporters.core import QaseCoreReporter


def _core(reporter) -> QaseCoreReporter:
    core = QaseCoreReporter.__new__(QaseCoreReporter)
    core.config = QaseConfig()
    core.logger = Mock()
    core.reporter = reporter
    core.fallback = None
    core.overhead = 0
    core._worker_losses = False
    return core


def test_undelivered_results_of_a_single_project():
    assert _core(Mock(lost_results=3)).undelivered_results() == 3


def test_undelivered_results_per_project_leave_out_projects_without_losses():
    assert _core(Mock(lost_results={"A": 2, "B": 0})).undelivered_results() == {"A": 2}


def test_a_reporter_without_a_counter_has_nothing_undelivered():
    assert _core(Mock(spec=["complete_run"])).undelivered_results() == 0


def test_worker_losses_add_to_the_run_counter():
    reporter = Mock(lost_results=1)
    _core(reporter).add_undelivered_results(2)
    assert reporter.lost_results == 3


def test_worker_losses_add_to_each_project():
    reporter = Mock(lost_results={"A": 0, "B": 1})
    _core(reporter).add_undelivered_results({"A": 2, "C": 1})
    assert reporter.lost_results == {"A": 2, "B": 1, "C": 1}


def test_worker_losses_do_not_run_the_fallback_with_results_this_process_does_not_hold():
    reporter = Mock(lost_results=0)
    core = _core(reporter)
    core.fallback = Mock()
    core.add_undelivered_results(2)

    core.complete_run()

    reporter.complete_run.assert_called_once()
    core.fallback.start_run.assert_not_called()
    assert any(call.args[1] == "warning" for call in core.logger.log.call_args_list)
