"""API calls outside the result upload retry, and config values that used to be lost silently."""

import json
import os
import threading
from unittest.mock import Mock, patch

import pytest

from qase.commons import retry as retry_module
from qase.commons.client.api_v1_client import ApiV1Client
from qase.commons.config import ConfigManager
from qase.commons.loader import TestOpsPlanLoader
from qase.commons.models.config.qaseconfig import LoggingConfig, Mode, QaseConfig
from qase.commons.models.config.testops import ProjectConfig, TestopsMultiConfig
from qase.commons.models.result import Execution
from qase.commons.reporters.core import QaseCoreReporter
from qase.commons.reporters.testops_multi import QaseTestOpsMulti
from qase.commons.retry import is_rejected_before_processing, send_with_retry


def _http_error(status: int) -> Exception:
    error = Exception(f"HTTP {status}")
    error.status = status
    return error


def _client(retries: int = 3) -> ApiV1Client:
    client = ApiV1Client.__new__(ApiV1Client)
    config = Mock()
    config.testops.api.timeout = 7
    config.testops.api.retries = retries
    config.testops.api.retry_backoff = 1
    config.testops.configurations.values = []
    config.testops.run.tags = ["global"]
    config.testops.run.external_link = None
    client.config = config
    client.logger = Mock()
    client.client = Mock()
    client.web = "https://app.qase.io"
    return client


@pytest.fixture(autouse=True)
def _no_backoff_sleep():
    with patch.object(retry_module.time, "sleep"):
        yield


@pytest.fixture
def clean_env(monkeypatch):
    for key in list(os.environ):
        if key.startswith("QASE_"):
            monkeypatch.delenv(key)
    return monkeypatch


# --- retry -----------------------------------------------------------------

def test_send_with_retry_returns_the_result_of_the_call():
    assert send_with_retry(lambda: 42, attempts=1, backoff=0) == 42


def test_send_with_retry_uses_the_given_predicate():
    call = Mock(side_effect=[_http_error(500), "ok"])
    with pytest.raises(Exception, match="500"):
        send_with_retry(call, attempts=3, backoff=0, retry_if=is_rejected_before_processing)
    assert call.call_count == 1


@pytest.mark.parametrize("status, expected", [(429, True), (503, True), (500, False),
                                              (502, False), (504, False), (400, False)])
def test_only_statuses_that_were_not_processed_are_safe_to_repeat(status, expected):
    assert is_rejected_before_processing(_http_error(status)) is expected


def test_a_transport_error_is_not_safe_to_repeat_for_non_idempotent_calls():
    assert is_rejected_before_processing(TimeoutError("read timed out")) is False


# --- API v1 client -----------------------------------------------------------

def test_get_project_retries_a_transient_failure():
    client = _client()
    with patch("qase.commons.client.api_v1_client.ProjectsApi") as projects_api:
        projects_api.return_value.get_project.side_effect = [
            _http_error(503), Mock(result=Mock())]
        assert client.get_project("DEMO") is not None
    assert projects_api.return_value.get_project.call_count == 2


def test_get_environment_retries_a_transient_failure():
    client = _client()
    env = Mock(slug="staging", id=5)
    with patch("qase.commons.client.api_v1_client.EnvironmentsApi") as environments_api:
        environments_api.return_value.get_environments.side_effect = [
            ConnectionError("reset"), Mock(result=Mock(entities=[env]))]
        assert client.get_environment("staging", "DEMO") == 5


def test_check_test_run_retries_a_transient_failure():
    client = _client()
    with patch("qase.commons.client.api_v1_client.RunsApi") as runs_api:
        runs_api.return_value.get_run.side_effect = [_http_error(502), Mock(result=Mock(id=1))]
        assert client.check_test_run("DEMO", 1) is True


def test_create_test_run_retries_when_rate_limited():
    client = _client()
    with patch("qase.commons.client.api_v1_client.RunsApi") as runs_api:
        runs_api.return_value.create_run.side_effect = [_http_error(429), Mock(result=Mock(id=9))]
        assert client.create_test_run("DEMO", "title", "description") == 9


def test_create_test_run_does_not_retry_when_the_run_may_exist():
    client = _client()
    with patch("qase.commons.client.api_v1_client.RunsApi") as runs_api:
        runs_api.return_value.create_run.side_effect = [_http_error(500), Mock(result=Mock(id=9))]
        with pytest.raises(Exception):
            client.create_test_run("DEMO", "title", "description")
    assert runs_api.return_value.create_run.call_count == 1


def test_complete_run_retry_after_a_lost_response_does_not_complete_twice():
    client = _client()
    with patch("qase.commons.client.api_v1_client.RunsApi") as runs_api:
        api = runs_api.return_value
        api.get_run.side_effect = [Mock(result=Mock(status=0)), Mock(result=Mock(status=1))]
        api.complete_run.side_effect = [_http_error(504)]
        client.complete_run("DEMO", 1)
    assert api.complete_run.call_count == 1
    assert api.get_run.call_count == 2


def test_create_test_run_uses_the_tags_and_link_it_is_given():
    client = _client()
    link = Mock()
    with patch("qase.commons.client.api_v1_client.RunsApi") as runs_api, \
            patch.object(client, "update_external_link") as update_link:
        runs_api.return_value.create_run.return_value = Mock(result=Mock(id=9))
        client.create_test_run("DEMO", "title", "description", tags=["proj"], external_link=link)
    run_create = runs_api.return_value.create_run.call_args.kwargs["run_create"]
    assert run_create.tags == ["proj"]
    update_link.assert_called_once_with("DEMO", 9, link)


def test_create_test_run_falls_back_to_the_global_tags():
    client = _client()
    with patch("qase.commons.client.api_v1_client.RunsApi") as runs_api:
        runs_api.return_value.create_run.return_value = Mock(result=Mock(id=9))
        client.create_test_run("DEMO", "title", "description")
    assert runs_api.return_value.create_run.call_args.kwargs["run_create"].tags == ["global"]


# --- testops_multi -----------------------------------------------------------

def test_multi_creates_each_run_with_its_project_tags_and_link():
    config = Mock(spec=QaseConfig)
    config.testops = Mock()
    config.testops.api.host = "qase.io"
    config.testops.batch.size = 200
    config.environment = None
    config.testops_multi = TestopsMultiConfig()
    tagged = ProjectConfig()
    tagged.set_code("A")
    tagged.set_run({"tags": ["a-tag"], "externalLink": {"type": "jiraCloud", "link": "A-1"}})
    plain = ProjectConfig()
    plain.set_code("B")
    config.testops_multi.set_projects([tagged, plain])
    client = Mock()
    client.create_test_run.side_effect = [1, 2]

    QaseTestOpsMulti(config, Mock(), client).start_run()

    first, second = client.create_test_run.call_args_list
    assert first.kwargs["tags"] == ["a-tag"]
    assert first.kwargs["external_link"].link == "A-1"
    # None, not []: the client then falls back to the global testops.run values.
    assert second.kwargs["tags"] is None
    assert second.kwargs["external_link"] is None


# --- plan loader -------------------------------------------------------------

@pytest.mark.parametrize("host, url", [
    ("qase.io", "https://api.qase.io/v1"),
    ("eu.qase.io", "https://api-eu.qase.io/v1"),
    ("acme.qase.io", "https://api-acme.qase.io/v1"),
])
def test_plan_loader_uses_the_api_client_host_pattern(host, url):
    loader = TestOpsPlanLoader("token", host=host)
    assert loader.client.configuration.host == url


def test_plan_loader_passes_the_timeout_and_retries():
    loader = TestOpsPlanLoader("token", timeout=7, retries=2, retry_backoff=0)
    case = Mock(case_id=3)
    with patch("qase.commons.loader.PlansApi") as plans_api:
        plans_api.return_value.get_plan.side_effect = [
            _http_error(503), Mock(result=Mock(cases=[case]))]
        assert loader.load("DEMO", 1) == [3]
    assert plans_api.return_value.get_plan.call_args.kwargs["_request_timeout"] == 7


def test_plan_loader_reports_failures_through_the_logger():
    logger = Mock()
    loader = TestOpsPlanLoader("token", logger=logger)
    with patch("qase.commons.loader.PlansApi") as plans_api:
        plans_api.return_value.get_plan.side_effect = _http_error(404)
        assert loader.load("DEMO", 1) == []
    logger.log.assert_called_once()
    assert logger.log.call_args.args[1] == "error"


# --- models ------------------------------------------------------------------

def test_execution_thread_is_the_thread_that_creates_the_result():
    names = []
    worker = threading.Thread(target=lambda: names.append(Execution().thread), name="worker-1")
    worker.start()
    worker.join()
    assert names[0].endswith("-worker-1")
    assert Execution().thread.endswith(f"-{threading.current_thread().name}")


@pytest.mark.parametrize("value, expected", [
    ("false", False), ("False", False), ("0", False), ("true", True), (True, True)])
def test_logging_options_parse_string_booleans(value, expected):
    logging_config = LoggingConfig()
    logging_config.set_console(value)
    logging_config.set_file(value)
    assert logging_config.console is expected
    assert logging_config.file is expected


def test_profiler_names_are_stripped():
    config = QaseConfig()
    config.set_profilers(["network", " db", " ", ""])
    assert config.profilers == ["network", "db"]


# --- ConfigManager -----------------------------------------------------------

def _manager(tmp_path, file_config=None) -> ConfigManager:
    path = tmp_path / "qase.config.json"
    if file_config is not None:
        path.write_text(json.dumps(file_config))
    return ConfigManager(config_file=str(path))


def test_unknown_mode_is_reported(tmp_path, clean_env, capsys):
    manager = _manager(tmp_path, {"mode": "testopz"})
    assert manager.config.mode is Mode.off
    assert "unknown mode 'testopz'" in capsys.readouterr().out


def test_unknown_mode_from_env_is_reported(tmp_path, clean_env, capsys):
    clean_env.setenv("QASE_FALLBACK", "reprot")
    _manager(tmp_path)
    assert "unknown fallback 'reprot'" in capsys.readouterr().out


def test_profilers_from_env_are_stripped(tmp_path, clean_env):
    clean_env.setenv("QASE_PROFILERS", "network, db")
    assert _manager(tmp_path).config.profilers == ["network", "db"]


def test_multi_default_project_from_env(tmp_path, clean_env):
    clean_env.setenv("QASE_TESTOPS_MULTI_DEFAULT_PROJECT", "PROJ2")
    assert _manager(tmp_path).config.testops_multi.default_project == "PROJ2"


def test_report_connection_local_is_read(tmp_path, clean_env):
    manager = _manager(tmp_path, {"report": {"connection": {
        "local": {"path": "./out", "format": "jsonp"}}}})
    assert manager.config.report.connection.path == "./out"
    assert manager.config.report.connection.format.value == "jsonp"


def test_flat_report_connection_wins_over_local(tmp_path, clean_env):
    manager = _manager(tmp_path, {"report": {"connection": {
        "path": "./flat", "local": {"path": "./nested", "format": "jsonp"}}}})
    assert manager.config.report.connection.path == "./flat"
    assert manager.config.report.connection.format.value == "jsonp"


def test_variables_override_the_file_but_not_the_env(tmp_path, clean_env):
    clean_env.setenv("QASE_TESTOPS_PROJECT", "FROM_ENV")
    manager = _manager(tmp_path, {"mode": "off", "testops": {"project": "FROM_FILE"}})
    manager.apply_variables({
        "QASE_MODE": "report",
        "QASE_TESTOPS_PROJECT": "FROM_VARIABLE",
        "OTHER": "ignored",
    })
    assert manager.config.mode is Mode.report
    assert manager.config.testops.project == "FROM_ENV"


# --- core --------------------------------------------------------------------

@pytest.mark.parametrize("fallback", [Mode.testops, Mode.testops_multi])
def test_unsupported_fallback_is_reported(fallback):
    reporter = QaseCoreReporter.__new__(QaseCoreReporter)
    reporter.config = QaseConfig()
    reporter.config.fallback = fallback
    reporter.logger = Mock()
    assert reporter._fallback_setup() is None
    reporter.logger.log_warning.assert_called_once()
