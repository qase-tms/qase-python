import time
import os
import shutil
import json
import re
from ..models import Result, Run, Attachment
from ..models.step import Step, StepType, StepTextData
from .. import QaseUtils, Logger
from ..util.host_data import get_host_info
from ..models.config.connection import Format
from ..models.config.qaseconfig import QaseConfig


def _convert_step_data_to_text(step: Step) -> None:
    """Convert step data to TEXT format for report serialization."""
    if step.data is None:
        return

    step_type = step.step_type
    data = step.data

    if step_type == StepType.TEXT:
        # Already in TEXT format, no conversion needed
        pass
    elif step_type == StepType.ASSERT:
        step.data = StepTextData(
            action=f"Assert: {data.message}",
            expected_result=str(data.expected)
        )
        step.data.input_data = str(data.actual)
    elif step_type == StepType.GHERKIN:
        step.data = StepTextData(
            action=f"{data.keyword} {data.name}",
            expected_result=None
        )
        step.data.input_data = data.data
    elif step_type == StepType.REQUEST:
        step.data = StepTextData(
            action=f"{data.request_method} {data.request_url}",
            expected_result=f"Status: {data.status_code}" if data.status_code else None
        )
        step.data.input_data = data.request_body
    elif step_type == StepType.DB_QUERY:
        step.data = StepTextData(
            action=f"SQL: {data.query}",
            expected_result=data.expected_result
        )
        step.data.input_data = data.connection_info
    elif step_type == StepType.SLEEP:
        step.data = StepTextData(
            action=f"Sleep {data.duration}ms",
            expected_result=None
        )
        step.data.input_data = None

    # Set step_type to TEXT after conversion
    step.step_type = StepType.TEXT

    # Recursively convert nested steps
    if step.steps:
        for nested_step in step.steps:
            _convert_step_data_to_text(nested_step)


class QaseReport:
    def __init__(
            self,
            config: QaseConfig,
            logger: Logger
    ):
        self.duration = 0
        self.results = []
        self.attachments = []
        self.config = config
        self.logger = logger

        self.report_path = self.config.report.connection.path
        self.format = self.config.report.connection.format

        self.start_time = None
        self.end_time = None
        self.run_id = None
        self.environment = self.config.environment

    def start_run(self):
        self._check_report_path()
        self.start_time = str(QaseUtils.get_real_time())

    def complete_run(self):
        self.end_time = str(QaseUtils.get_real_time())
        self._compile_report()

    def complete_worker(self):
        pass

    def add_result(self, result: Result):
        for attachment in result.attachments:
            self._persist_attachment(attachment)

        if result.steps:
            self._persist_attachments_in_steps(result.steps)

        self._store_result(result)

    def set_run_id(self, run_id):
        self.run_id = run_id

    def add_attachment(self, attachment: Attachment) -> None:
        self.attachments.append(attachment)

    def get_results(self):
        return self.results

    def set_results(self, results):
        # Called on fallback with what the TestOps reporter held: a list, or
        # a dict of lists per project. The report is compiled from results/,
        # so they have to be written there, not kept in memory.
        if isinstance(results, dict):
            results = [result for project_results in results.values() for result in project_results]
        for result in results:
            self.add_result(result)

    def _persist_attachment(self, attachment: Attachment):
        if attachment.content:
            if isinstance(attachment.content, str):
                mode = "w"
            if isinstance(attachment.content, bytes):
                mode = "wb"

            file_path = f"{self.report_path}/attachments/{attachment.id}-{attachment.file_name}"
            with open(file_path, mode) as f:
                f.write(attachment.content)
            # Clear content to save memory and avoid double writing
            attachment.content = None
            attachment.file_path = file_path

        elif attachment.file_path:
            file_path = f"{self.report_path}/attachments/{attachment.id}-{attachment.file_name}"
            shutil.copy2(os.path.abspath(attachment.file_path),
                         f"{self.report_path}/attachments/{attachment.id}-{attachment.file_name}")
            attachment.file_path = file_path

    def _persist_attachments_in_steps(self, steps: list):
        for step in steps:
            if step.execution.attachments:
                for attachment in step.execution.attachments:
                    self._persist_attachment(attachment)
                if step.steps:
                    self._persist_attachments_in_steps(step.steps)

    # Method saves result to a file
    def _store_result(self, result: Result):
        # Convert all step data to TEXT format for report
        if result.steps:
            for step in result.steps:
                _convert_step_data_to_text(step)
        self._store_object(result, self.report_path + "/results/", result.id)

    def _check_report_path(self):
        for path in [self.report_path, self.report_path + "/results/", self.report_path + "/attachments/"]:
            self._recreate_dir(path)

    @staticmethod
    def _recreate_dir(path):
        if os.path.exists(path):
            shutil.rmtree(path)
        os.makedirs(path)

    def _update_run_duration(self, time):
        self.duration += time

    # Method builds final report
    def _compile_report(self):
        results = []
        for file in os.listdir(self.report_path + "/results"):
            with open(self.report_path + "/results/" + file, 'r') as source:
                results.append(self._read_object(source))

        start_time = self.start_time
        if start_time is None:
            # Parallel runners (pabot, xdist): the process that builds the report
            # is not always the one that started the run.
            starts = [r["execution"]["start_time"] for r in results
                      if r.get("execution", {}).get("start_time") is not None]
            start_time = min(starts) if starts else self.end_time

        run = Run(
            title="Test run",
            start_time=float(start_time),
            end_time=float(self.end_time),
            environment=self.environment
        )
        for result in results:
            run.add_result(result)

        run.add_host_data(get_host_info(None, None))

        self._store_object(run, self.report_path, "run")

    # Saves a model to a file
    def _store_object(self, object, path, filename):
        data = object.__str__()
        if self.format == Format.jsonp:
            data = f"qaseJsonp({data});"
        with open(f"{path}/{filename}.{self.format.value}", 'w', encoding='utf-8') as f:
            f.write(data)

    def _read_object(self, source):
        data = source.read()
        if self.format == Format.json:
            return json.loads(data)
        elif self.format == Format.jsonp:
            jsonp_pattern = r'\w+\(\s*({[\s\S]*})\s*\);'
            match = re.search(jsonp_pattern, data)
            if match:
                data = match.group(1)
                return json.loads(data)
            else:
                raise ValueError('Invalid JSONP format')
        raise ValueError('Unknown format')
