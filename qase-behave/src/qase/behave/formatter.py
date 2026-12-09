import json
import os

from behave.formatter.base import Formatter
from behave.model import Feature, Scenario, Step
from qase.commons import ConfigManager
from qase.commons.reporters import QaseCoreReporter

from qase.behave.utils import (
    filter_scenarios, parse_scenario, parse_step,
    parse_scenario_from_json, parse_step_from_json,
)
from qase.behave.qase_global import qase


class QaseFormatter(Formatter):
    name = 'qase'
    description = 'Qase.io formatter'

    # Lock file paths for BehaveX worker coordination
    _run_id_file = "qase_behavex_run_id"
    _lock_file = "qase_behavex.lock"

    def __init__(self, stream_opener=None, config=None):
        self._behavex_mode = stream_opener is None and config is None
        self._is_behavex_worker = False
        self.__already_started = False
        self.__case_ids = []
        self.__current_scenario = None
        self.__current_raw_scenario = None
        self.__current_step_start = None

        if not self._behavex_mode:
            super().__init__(stream_opener, config)
            userdata = config.userdata
            self._is_behavex_worker = 'worker_id' in userdata

            cfg = self.__parse_config(userdata)
            self.reporter = QaseCoreReporter(cfg, 'behave', 'qase-behave')

            if self._is_behavex_worker:
                self._init_worker_run()
        else:
            self.reporter = None

    def _init_worker_run(self):
        """Initialize run in BehaveX worker mode with lock file coordination."""
        from filelock import FileLock

        with FileLock(self._lock_file):
            if os.path.exists(self._run_id_file):
                self._load_shared_run_id()
            else:
                run_id = self.reporter.start_run()
                with open(self._run_id_file, "w") as f:
                    # JSON keeps the dict of run ids used by testops_multi mode.
                    f.write(json.dumps(run_id))

        self.__already_started = True

    def uri(self, uri):
        if self.__already_started:
            return

        if not self._is_behavex_worker:
            self.reporter.start_run()

        execution_plan = self.reporter.get_execution_plan()
        self.__case_ids = execution_plan if execution_plan else []
        self.__already_started = True

    def feature(self, feature: Feature):
        feature.scenarios = filter_scenarios(
            self.__case_ids, feature.scenarios)

    def scenario(self, scenario: Scenario):
        self.__finalize_current_scenario()
        self.__current_scenario = parse_scenario(scenario, self.reporter.logger)
        self.__current_raw_scenario = scenario
        qase._set_current_scenario(self.__current_scenario)
        qase._set_current_step(None)
        self.__current_step_start = None

    def __finalize_current_scenario(self):
        """Complete and send the in-flight scenario, if any.

        A ``before_scenario``/``after_scenario`` hook failure is invisible
        to ``result()`` -- if ``before_scenario`` fails, behave skips every
        step so ``result()`` is never called at all, and the parsed
        scenario keeps the optimistic 'passed' default set by
        ``parse_scenario``. Check the raw behave ``Scenario``'s
        ``hook_failed`` (present since behave 1.2.6) here instead, and
        never let it downgrade a real step failure.
        """
        if self.__current_scenario is None or self.__current_scenario.ignore:
            self.__current_scenario = None
            self.__current_raw_scenario = None
            return

        if (self.__current_raw_scenario is not None and
                getattr(self.__current_raw_scenario, 'hook_failed', False) and
                self.__current_scenario.execution.status != 'failed'):
            self.__current_scenario.execution.set_status('invalid')

        # A scenario excluded by --tags or skipped from a hook never gets a
        # result() call, so only behave's own status tells it apart from a pass.
        raw_status = getattr(getattr(self.__current_raw_scenario, 'status', None), 'name', None)
        if raw_status in ('skipped', 'untested') and self.__current_scenario.execution.status == 'passed':
            self.__current_scenario.execution.set_status('skipped')

        self.__current_scenario.execution.complete()
        self.reporter.add_result(self.__current_scenario)
        self.__current_scenario = None
        self.__current_raw_scenario = None

    def step(self, step):
        """Capture the real wall-clock start of the upcoming step.

        Behave calls ``formatter.step()`` immediately before executing
        the step (after ``before_step`` hooks). Without this, parse_step
        would later derive ``start_time = result_callback_time - duration``,
        which absorbs any ``after_step`` hook latency into the next
        step's absolute timestamps.
        """
        from qase.commons.utils import QaseUtils
        self.__current_step_start = QaseUtils.get_real_time()

    def result(self, result: Step):
        step = parse_step(result, start_time=self.__current_step_start)
        self.__current_step_start = None
        qase._set_current_step(step)

        if step.execution.status != 'passed':
            if step.execution.status == 'failed':
                # A before_step/after_step hook failure or an undefined step is
                # a broken test, like a setup/teardown error; any other
                # step-body failure is a real test failure. The step itself
                # stays 'failed': Qase rejects 'invalid' as a step status.
                broken = getattr(result, 'hook_failed', False) or result.status.name == 'undefined'
                self.__current_scenario.execution.set_status('invalid' if broken else 'failed')
            else:
                self.__current_scenario.execution.set_status(step.execution.status)

            if result.error_message:
                self.__current_scenario.execution.stacktrace = result.error_message
        self.__current_scenario.steps.append(step)
        qase._set_current_step(None)

    def eof(self):
        self.__finalize_current_scenario()

    def close(self):
        if self._is_behavex_worker:
            self.reporter.complete_worker()
        else:
            self.reporter.complete_worker()
            self.reporter.complete_run()

    def launch_json_formatter(self, json_data):
        """BehaveX post-execution formatter entry point.

        Called by BehaveX's FormatterManager after all parallel workers complete.
        Receives consolidated JSON with all test results.
        """
        if self.reporter is None:
            cfg = ConfigManager()
            self.reporter = QaseCoreReporter(cfg, 'behave', 'qase-behave')

        # Check if workers already sent results (lock file exists)
        if os.path.exists(self._run_id_file):
            self._load_shared_run_id()
            self.reporter.complete_run()
            self._cleanup_lock_files()
            return

        # Workers didn't run QaseFormatter — process JSON ourselves
        self.reporter.start_run()

        time_offset = self._compute_time_offset(json_data)

        for feature in json_data.get('features', []):
            feature_filename = feature.get('filename', '')
            for scenario_dict in feature.get('scenarios', []):
                result = parse_scenario_from_json(
                    scenario_dict, feature_filename, time_offset=time_offset,
                    logger=self.reporter.logger,
                )

                if result.ignore:
                    continue

                # Background steps first
                background = scenario_dict.get('background') or {}
                for step_dict in background.get('steps', []):
                    step = parse_step_from_json(step_dict, time_offset=time_offset)
                    result.steps.append(step)

                # Regular steps
                for step_dict in scenario_dict.get('steps', []):
                    step = parse_step_from_json(step_dict, time_offset=time_offset)
                    result.steps.append(step)

                self.reporter.add_result(result)

        self.reporter.complete_worker()
        self.reporter.complete_run()

    @staticmethod
    def _compute_time_offset(json_data) -> float:
        """Offset added to every BehaveX scenario/step timestamp.

        BehaveX records absolute timestamps from before this Qase run was
        created, and the API rejects test results whose start_time predates
        the run. Shift all timestamps by the same constant so the earliest
        scenario lands at "now" — the relative ordering and durations
        between scenarios/steps (including worker parallelism) are
        preserved, but the whole timeline ends up inside the run window.
        """
        earliest_ms = None
        for feature in json_data.get('features', []):
            for scenario_dict in feature.get('scenarios', []):
                sc_start = scenario_dict.get('start')
                if sc_start is None:
                    continue
                if earliest_ms is None or sc_start < earliest_ms:
                    earliest_ms = sc_start
        if earliest_ms is None:
            return 0.0
        from qase.commons.utils import QaseUtils
        return QaseUtils.get_real_time() - (earliest_ms / 1000.0)

    def _load_shared_run_id(self):
        with open(self._run_id_file, "r") as f:
            raw = f.read().strip()
        try:
            run_id = json.loads(raw)
        except ValueError:
            run_id = raw
        if run_id is None:
            return
        self.reporter.set_run_id(run_id if isinstance(run_id, dict) else str(run_id))

    def _cleanup_lock_files(self):
        """Remove lock and run_id files."""
        for path in (self._run_id_file, self._lock_file):
            try:
                os.remove(path)
            except FileNotFoundError:
                pass

    @staticmethod
    def __parse_config(userdata) -> ConfigManager:
        cfg_mgr = ConfigManager()

        if 'qase-mode' in userdata:
            cfg_mgr.config.set_mode(userdata['qase-mode'])

        if 'qase-fallback' in userdata:
            cfg_mgr.config.set_fallback(userdata['qase-fallback'])

        if 'qase-environment' in userdata:
            cfg_mgr.config.set_environment(userdata['qase-environment'])

        if 'qase-root-suite' in userdata:
            cfg_mgr.config.set_root_suite(userdata['qase-root-suite'])

        if 'qase-debug' in userdata:
            cfg_mgr.config.set_debug(userdata['qase-debug'])

        if 'qase-exclude-params' in userdata:
            cfg_mgr.config.set_exclude_params(
                [param.strip() for param in userdata['qase-exclude-params'].split(',')])

        if 'qase-testops-project' in userdata:
            cfg_mgr.config.testops.set_project(
                userdata['qase-testops-project'])

        if 'qase-testops-api-token' in userdata:
            cfg_mgr.config.testops.api.set_token(
                userdata['qase-testops-api-token'])

        if 'qase-testops-api-host' in userdata:
            cfg_mgr.config.testops.api.set_host(
                userdata['qase-testops-api-host'])

        if 'qase-testops-run-title' in userdata:
            cfg_mgr.config.testops.run.set_title(
                userdata['qase-testops-run-title'])

        if 'qase-testops-run-description' in userdata:
            cfg_mgr.config.testops.run.set_description(
                userdata['qase-testops-run-description'])

        if 'qase-testops-run-complete' in userdata:
            cfg_mgr.config.testops.run.set_complete(
                userdata['qase-testops-run-complete'])

        if 'qase-testops-run-tags' in userdata:
            cfg_mgr.config.testops.run.set_tags(
                [tag.strip() for tag in userdata['qase-testops-run-tags'].split(',')])

        if 'qase-testops-run-external-link-type' in userdata:
            if not cfg_mgr.config.testops.run.external_link:
                from qase.commons.models.external_link import ExternalLinkConfig
                cfg_mgr.config.testops.run.external_link = ExternalLinkConfig()
            cfg_mgr.config.testops.run.external_link.set_type(userdata['qase-testops-run-external-link-type'])

        if 'qase-testops-run-external-link-url' in userdata:
            if not cfg_mgr.config.testops.run.external_link:
                from qase.commons.models.external_link import ExternalLinkConfig
                cfg_mgr.config.testops.run.external_link = ExternalLinkConfig()
            cfg_mgr.config.testops.run.external_link.set_link(userdata['qase-testops-run-external-link-url'])

        if 'qase-testops-plan-id' in userdata:
            cfg_mgr.config.testops.plan.set_id(
                userdata['qase-testops-plan-id'])

        if 'qase-testops-run-id' in userdata:
            cfg_mgr.config.testops.run.set_id(userdata['qase-testops-run-id'])

        if 'qase-execution-plan-path' in userdata:
            cfg_mgr.config.execution_plan.set_path(
                userdata['qase-execution-plan-path'])

        if 'qase-testops-batch-size' in userdata:
            cfg_mgr.config.testops.batch.set_size(
                userdata['qase-testops-batch-size'])

        if 'qase-testops-defect' in userdata:
            cfg_mgr.config.testops.set_defect(userdata['qase-testops-defect'])

        if 'qase-testops-configurations-values' in userdata:
            # Parse configurations from userdata
            # Format: "group1=value1,group2=value2"
            config_pairs = userdata['qase-testops-configurations-values'].split(',')
            for pair in config_pairs:
                if '=' in pair:
                    name, config_value = pair.split('=', 1)
                    cfg_mgr.config.testops.configurations.add_value(name.strip(), config_value.strip())

        if 'qase-testops-configurations-create-if-not-exists' in userdata:
            cfg_mgr.config.testops.configurations.set_create_if_not_exists(
                userdata['qase-testops-configurations-create-if-not-exists'])

        if 'qase-testops-status-filter' in userdata:
            cfg_mgr.config.testops.set_status_filter(
                [status.strip() for status in userdata['qase-testops-status-filter'].split(',')])

        if 'qase-testops-show-public-report-link' in userdata:
            cfg_mgr.config.testops.set_show_public_report_link(
                userdata['qase-testops-show-public-report-link'])

        if 'qase-status-mapping' in userdata:
            # Parse status mapping from userdata
            # Format: "source1=target1,source2=target2"
            mapping_dict = {}
            pairs = userdata['qase-status-mapping'].split(',')
            for pair in pairs:
                pair = pair.strip()
                if pair and '=' in pair:
                    source_status, target_status = pair.split('=', 1)
                    mapping_dict[source_status.strip()] = target_status.strip()
            cfg_mgr.config.set_status_mapping(mapping_dict)

        if 'qase-report-driver' in userdata:
            cfg_mgr.config.report.set_driver(userdata['qase-report-driver'])

        if 'qase-report-connection-path' in userdata:
            cfg_mgr.config.report.connection.set_path(
                userdata['qase-report-connection-path'])

        if 'qase-report-connection-format' in userdata:
            cfg_mgr.config.report.connection.set_format(
                userdata['qase-report-connection-format'])

        if 'qase-logging-console' in userdata:
            cfg_mgr.config.logging.set_console(userdata['qase-logging-console'])

        if 'qase-logging-file' in userdata:
            cfg_mgr.config.logging.set_file(userdata['qase-logging-file'])

        # Update logger with final logging options after all options are processed
        from qase.commons.logger import LoggingOptions
        logging_options = LoggingOptions(
            console=cfg_mgr.config.logging.console if cfg_mgr.config.logging.console is not None else True,
            file=cfg_mgr.config.logging.file if cfg_mgr.config.logging.file is not None else cfg_mgr.config.debug
        )
        cfg_mgr.logger = cfg_mgr.logger.__class__(debug=cfg_mgr.config.debug, logging_options=logging_options)

        return cfg_mgr
