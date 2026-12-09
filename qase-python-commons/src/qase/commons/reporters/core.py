import time

from ..config import ConfigManager
from ..logger import Logger

from .report import QaseReport
from .testops import QaseTestOps
from .testops_multi import QaseTestOpsMulti

from ..models import Result, Attachment, Runtime
from ..models.config.qaseconfig import Mode
from typing import Union, List, Dict

from ..util import get_host_info
from ..util.token_masker import sanitize_config_for_log
from ..status_mapping.status_mapping import StatusMapping
from ..exceptions.reporter import ReporterException

"""
    CoreReporter is a facade for all reporters and it is used to initialize and manage them.
    It is also used to pass configuration and logger to reporters, handle fallback logic and error handling.
"""


def _is_auth_error(exc):
    """Check if an exception indicates authentication failure."""
    try:
        from qase.api_client_v2.exceptions import (
            UnauthorizedException,
            ForbiddenException,
        )
        if isinstance(exc, (UnauthorizedException, ForbiddenException)):
            return True
    except ImportError:
        pass
    # Check string representation as fallback for wrapped exceptions
    exc_str = str(exc).lower()
    return "401" in exc_str or "403" in exc_str or "unauthorized" in exc_str


def _is_network_error(exc):
    """Check if an exception indicates a network/connection failure."""
    if isinstance(exc, (ConnectionError, OSError)):
        return True
    try:
        from urllib3.exceptions import MaxRetryError, NewConnectionError
        if isinstance(exc, (MaxRetryError, NewConnectionError)):
            return True
    except ImportError:
        pass
    return False


class QaseCoreReporter:
    def __init__(self, config: ConfigManager, framework: Union[str, None] = None,
                 reporter_name: Union[str, None] = None):
        config.validate_config()
        self.config = config.config
        # Use the logger from ConfigManager instead of creating a new one
        self.logger = config.logger
        self._execution_plan = None
        self.profilers = []
        self.overhead = 0
        self._worker_losses = False

        self.status_mapping = self._build_status_mapping(self.config.status_mapping)
        if not self.status_mapping.is_empty():
            self.logger.log_debug(f"Status mapping initialized: {self.status_mapping}")

        self.fallback = self._fallback_setup()

        self.logger.log_debug(f"Config: {sanitize_config_for_log(self.config)}")

        host_data = get_host_info(framework, reporter_name)
        self.logger.log_debug(f"Host data: {host_data}")

        # Store framework and reporter_name for passing to reporters
        self.framework = framework
        self.reporter_name = reporter_name
        self.host_data = host_data

        # Reading reporter mode from config file
        mode = self.config.mode

        if mode == Mode.testops:
            try:
                self._load_testops_plan()
                # Create API client with host_data for headers
                from ..client.api_v2_client import ApiV2Client
                api_client = ApiV2Client(self.config, self.logger, host_data=host_data,
                                         framework=framework, reporter_name=reporter_name)
                self.reporter = QaseTestOps(config=self.config, logger=self.logger, client=api_client)
            except ReporterException as e:
                original = e.args[0] if e.args and not isinstance(e.args[0], str) else e
                if _is_auth_error(original):
                    self.logger.log(
                        "Authentication failed for TestOps reporter. "
                        "Check API token and permissions. "
                        f"Host: {self.config.testops.api.host}",
                        "error",
                    )
                elif _is_network_error(original):
                    self.logger.log(
                        "Network error connecting to TestOps. "
                        f"Host: {self.config.testops.api.host}. "
                        f"Error: {original}",
                        "error",
                    )
                else:
                    self.logger.log(
                        f"Failed to initialize TestOps reporter: {original}",
                        "error",
                    )
                self.logger.log("Using fallback reporter.", "info")
                self.reporter = self.fallback
            except Exception as e:
                self.logger.log(
                    f"Unexpected error initializing TestOps reporter: "
                    f"{type(e).__name__}: {e}",
                    "error",
                )
                self.logger.log("Using fallback reporter.", "info")
                self.reporter = self.fallback
        elif mode == Mode.testops_multi:
            try:
                # Create API client with host_data for headers
                from ..client.api_v2_client import ApiV2Client
                api_client = ApiV2Client(self.config, self.logger, host_data=host_data,
                                         framework=framework, reporter_name=reporter_name)
                self.reporter = QaseTestOpsMulti(config=self.config, logger=self.logger, client=api_client)
            except ReporterException as e:
                original = e.args[0] if e.args and not isinstance(e.args[0], str) else e
                if _is_auth_error(original):
                    self.logger.log(
                        "Authentication failed for TestOps Multi reporter. "
                        "Check API token and permissions. "
                        f"Host: {self.config.testops.api.host}",
                        "error",
                    )
                elif _is_network_error(original):
                    self.logger.log(
                        "Network error connecting to TestOps. "
                        f"Host: {self.config.testops.api.host}. "
                        f"Error: {original}",
                        "error",
                    )
                else:
                    self.logger.log(
                        f"Failed to initialize TestOps Multi reporter: {original}",
                        "error",
                    )
                self.logger.log("Using fallback reporter.", "info")
                self.reporter = self.fallback
            except Exception as e:
                self.logger.log(
                    f"Unexpected error initializing TestOps Multi reporter: "
                    f"{type(e).__name__}: {e}",
                    "error",
                )
                self.logger.log("Using fallback reporter.", "info")
                self.reporter = self.fallback
        elif mode == Mode.report:
            self.reporter = QaseReport(config=self.config, logger=self.logger)
        else:
            self.reporter = None

    def start_run(self) -> Union[str, Dict[str, str], None]:
        if self.reporter:
            try:
                ts = time.time()
                self.logger.log_debug("Starting run")
                run_id = self.reporter.start_run()
                if isinstance(run_id, dict):
                    # Multi-project mode returns dict of project -> run_id
                    self.logger.log_debug(f"Run IDs: {run_id}")
                else:
                    # Single project mode returns single run_id
                    self.logger.log_debug(f"Run ID: {run_id}")
                self.overhead += time.time() - ts
                return run_id
            except Exception as e:
                self.logger.log('Failed to start run', 'info')
                self.logger.log(e, 'error')
                if self._can_fallback():
                    self._run_fallback()
                else:
                    self.logger.log('Disabling reporting', 'info')
                    self.reporter = None
                return None

        return None

    def complete_run(self) -> None:
        if self.reporter:
            try:
                ts = time.time()
                self.reporter.complete_run()
                self.overhead += time.time() - ts
                self.logger.log(f"Overhead for Qase Report: {round(self.overhead * 1000)}ms", 'info')
            except Exception as e:
                # We don't want to disable reporting here
                self.logger.log('Failed to complete run', 'info')
                self.logger.log(e, 'error')

            if self._can_fallback() and self._has_undelivered_results():
                if self._worker_losses:
                    # The results are held by the worker processes, not by this one.
                    self.logger.log('Results not delivered by worker processes are not saved by '
                                    'the fallback reporter', 'warning')
                    return
                self.logger.log('Some results were not delivered, saving all results with the fallback reporter',
                                'info')
                self._run_fallback()
                self.complete_run()

    def add_result(self, result: Result) -> None:
        if self.reporter:
            try:
                ts = time.time()
                self.logger.log_debug(f"Adding result {result}")

                # Apply status mapping before adding result
                self._apply_status_mapping(result)

                self.reporter.add_result(result)

                self.logger.log_debug(f"Result {result.get_title()} added")
                self.overhead += time.time() - ts
            except Exception as e:
                # Log error, disable reporting and continue
                self.logger.log(f'Failed to add result {result.get_title()}', 'info')
                self.logger.log(e, 'error')
                self._run_fallback()

    def add_attachment(self, attachment: Attachment) -> None:
        if self.reporter:
            try:
                ts = time.time()
                self.logger.log_debug(f"Adding attachment {attachment}")
                self.reporter.add_attachment(attachment)
                self.logger.log_debug(f"Attachment {attachment.id} added")
                self.overhead += time.time() - ts
            except Exception as e:
                # Log error and run fallback
                self.logger.log('Failed to add attachment', 'info')
                self.logger.log(e, 'error')
                self._run_fallback()

    def setup_profilers(self, runtime: Runtime) -> None:
        profilers = self.config.profilers

        for profiler in profilers:
            if profiler == "network":
                # Lazy import
                from ..profilers import NetworkProfilerSingleton
                skip_domains = [self.config.testops.api.host]
                skip_domains.extend(self.config.network_profiler.exclude_hosts)
                NetworkProfilerSingleton.init(runtime=runtime,
                                              skip_domains=skip_domains)
                self.profilers.append(NetworkProfilerSingleton.get_instance())
            if profiler == "sleep":
                from ..profilers import SleepProfiler
                self.profilers.append(SleepProfiler(runtime=runtime))
            if profiler == "db":
                from ..profilers import DatabaseProfilerSingleton
                DatabaseProfilerSingleton.init(runtime=runtime)
                self.profilers.append(DatabaseProfilerSingleton.get_instance())

    def enable_profilers(self) -> None:
        if self.reporter:
            for profiler in self.profilers:
                profiler.enable()

    def disable_profilers(self) -> None:
        if self.reporter:
            for profiler in self.profilers:
                profiler.disable()

    def set_run_id(self, run_id) -> None:
        if self.reporter:
            try:
                # Multi-project mode: run_id is a dict of project -> run_id.
                # Dispatch to set_run_ids so each project gets seeded.
                if isinstance(run_id, dict) and hasattr(self.reporter, 'set_run_ids'):
                    self.reporter.set_run_ids(run_id)
                else:
                    self.reporter.set_run_id(run_id)
            except Exception as e:
                # Log error and run fallback
                self.logger.log('Failed to set run id', 'info')
                self.logger.log(e, 'error')
                self._run_fallback()

    def complete_worker(self) -> None:
        if self.reporter:
            try:
                self.reporter.complete_worker()
            except Exception as e:
                # Log error and run fallback
                self.logger.log('Failed to complete worker', 'info')
                self.logger.log(e, 'error')
                self._run_fallback()

    def undelivered_results(self) -> Union[int, Dict[str, int]]:
        """Results this process failed to send: a count, or counts per project in testops_multi mode."""
        lost = getattr(self.reporter, 'lost_results', 0)
        if isinstance(lost, dict):
            return {project: count for project, count in lost.items() if count}
        return lost if isinstance(lost, int) else 0

    def add_undelivered_results(self, lost: Union[int, Dict[str, int]]) -> None:
        """Count results that worker processes failed to send, so the run is not completed."""
        if not lost or self.reporter is None:
            return
        current = getattr(self.reporter, 'lost_results', None)
        if isinstance(current, dict) and isinstance(lost, dict):
            for project, count in lost.items():
                current[project] = current.get(project, 0) + count
        elif isinstance(current, int) and isinstance(lost, int):
            self.reporter.lost_results = current + lost
        else:
            return
        self._worker_losses = True

    def get_execution_plan(self) -> Union[None, List[int]]:
        return self._execution_plan

    def _can_fallback(self) -> bool:
        # After a failed TestOps init the fallback is already the active reporter;
        # restarting it would wipe the results it has written.
        return self.fallback is not None and self.reporter is not self.fallback

    def _has_undelivered_results(self) -> bool:
        lost = getattr(self.reporter, 'lost_results', 0)
        if isinstance(lost, dict):
            lost = sum(lost.values())
        return isinstance(lost, int) and lost > 0

    def _run_fallback(self) -> None:
        if self._can_fallback():
            try:
                results = self.reporter.get_results()

                self.fallback.start_run()
                self.reporter = self.fallback
                self.reporter.set_results(results)
                self.fallback = None
            except Exception as e:
                # Log error, disable reporting and continue
                self.logger.log('Failed to run fallback', 'info')
                self.logger.log(e, 'error')
                self.reporter = None

    def _load_testops_plan(self) -> None:
        try:
            if self.config.testops.plan.id is not None:
                from .. import TestOpsPlanLoader

                # Load test plan data from Qase TestOps
                api = self.config.testops.api
                loader = TestOpsPlanLoader(
                    api_token=api.token,
                    host=api.host,
                    timeout=api.timeout,
                    logger=self.logger,
                    retries=api.retries,
                    retry_backoff=api.retry_backoff,
                )
                self._execution_plan = loader.load(self.config.testops.project,
                                                   int(self.config.testops.plan.id))
        except Exception as e:
            self.logger.log('Failed to load test plan from Qase TestOps', 'info')
            self.logger.log(e, 'error')

    def _build_status_mapping(self, mapping) -> StatusMapping:
        if not isinstance(mapping, dict):
            self.logger.log_warning(
                "Status mapping must be a dictionary, "
                f"got {type(mapping).__name__}; ignoring it")
            return StatusMapping()

        statuses = StatusMapping.VALID_STATUSES
        valid = {}
        for source, target in mapping.items():
            if source in statuses and target in statuses:
                valid[source] = target
            else:
                self.logger.log_warning(
                    f"Ignoring status mapping '{source}={target}': valid statuses are "
                    f"{', '.join(sorted(statuses))}")
        return StatusMapping.from_dict(valid)

    def _fallback_setup(self) -> Union[QaseReport, None]:
        if self.config.fallback == Mode.report:
            return QaseReport(config=self.config, logger=self.logger)
        if self.config.fallback in (Mode.testops, Mode.testops_multi):
            self.logger.log_warning(
                f"Fallback '{self.config.fallback.value}' is not supported and is "
                "ignored: only 'report' can be used as a fallback")
        return None

    def _apply_status_mapping(self, result: Result) -> None:
        """
        Apply status mapping to a test result.
        
        This method applies the configured status mapping to the result's execution status.
        The mapping is applied before the result is sent to the reporter.
        
        Args:
            result: Test result to apply status mapping to
        """
        if self.status_mapping.is_empty():
            return
        
        original_status = result.get_status()
        if not original_status:
            return
        
        mapped_status = self.status_mapping.apply_mapping(original_status)
        
        if mapped_status != original_status:
            result.execution.set_status(mapped_status)
            self.logger.log_debug(f"Status mapped for '{result.get_title()}': {original_status} -> {mapped_status}")
