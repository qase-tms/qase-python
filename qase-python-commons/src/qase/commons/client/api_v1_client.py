from datetime import datetime, timezone
from typing import Union, List

import certifi
from qase.api_client_v1 import ApiClient, ProjectsApi, Project, EnvironmentsApi, RunsApi, AttachmentsApi, \
    AttachmentGet, RunCreate, ConfigurationsApi, ConfigurationCreate, ConfigurationGroupCreate, RunPublic
from qase.api_client_v1.models.attachmentupload import Attachmentupload
from qase.api_client_v1.configuration import Configuration
from .. import Logger
from .base_api_client import BaseApiClient
from ..retry import send_with_retry, is_rejected_before_processing
from ..util.api_host import get_api_url, get_web_app_url
from ..exceptions.reporter import ReporterException
from ..models import Attachment
from ..models.config.framework import Video, Trace
from ..models.config.qaseconfig import QaseConfig
from ..models.config.testops import ConfigurationValue


class ApiV1Client(BaseApiClient):
    def __init__(self, config: QaseConfig, logger: Logger):
        self.logger = logger
        self.config = config
        self.__authors = {}

        try:
            self.logger.log_debug("Preparing API client")
            configuration = Configuration()
            configuration.api_key['TokenAuth'] = self.config.testops.api.token
            configuration.ssl_ca_cert = certifi.where()
            # See the note in ApiV2Client: urllib3's default retry policy is
            # pinned off so it cannot multiply with the application-level one.
            configuration.retries = 0
            host = self.config.testops.api.host
            self.web = get_web_app_url(host)
            configuration.host = get_api_url(host, 'v1')

            self.client = ApiClient(configuration)
            self.logger.log_debug("API client prepared")
        except Exception as e:
            self.logger.log(f"Error at preparing API client: {e}", "error")
            raise ReporterException(e)

    def _with_retry(self, call, retry_if=None):
        kwargs = {} if retry_if is None else {"retry_if": retry_if}
        return send_with_retry(
            call,
            attempts=self.config.testops.api.retries,
            backoff=self.config.testops.api.retry_backoff,
            logger=self.logger,
            **kwargs,
        )

    def get_project(self, project_code: str) -> Union[Project, None]:
        try:
            self.logger.log_debug(f"Getting project {project_code}")
            response = self._with_retry(lambda: ProjectsApi(self.client).get_project(
                code=project_code, _request_timeout=self.config.testops.api.timeout
            ))
            if hasattr(response, 'result'):
                self.logger.log_debug(f"Project {project_code} found: {response.result.to_json()}")
                return response.result
            raise ReporterException("Unable to find given project code")
        except Exception as e:
            self.logger.log("Exception when calling ProjectApi->get_project: %s\n" % e, "error")
            raise ReporterException("Exception when calling ProjectApi")

    def get_environment(self, environment: str, project_code: str) -> Union[str, None]:
        try:
            self.logger.log_debug(f"Getting environment {environment}")
            api_instance = EnvironmentsApi(self.client)
            response = self._with_retry(lambda: api_instance.get_environments(
                code=project_code, _request_timeout=self.config.testops.api.timeout
            ))
            if hasattr(response, 'result') and hasattr(response.result, 'entities'):
                for env in response.result.entities:
                    if env.slug == environment:
                        self.logger.log_debug(f"Environment {environment} found: {env.to_json()}")
                        return env.id
            self.logger.log_debug(f"Environment {environment} not found")
            return None
        except Exception as e:
            self.logger.log("Exception when calling EnvironmentsApi->get_environments: %s\n" % e, "error")
            raise ReporterException(e)

    def get_configurations(self, project_code: str):
        """Get all configurations for the project"""
        try:
            self.logger.log_debug(f"Getting configurations for project {project_code}")
            api_instance = ConfigurationsApi(self.client)
            response = self._with_retry(lambda: api_instance.get_configurations(
                code=project_code, _request_timeout=self.config.testops.api.timeout
            ))
            if hasattr(response, 'result') and hasattr(response.result, 'entities'):
                return response.result.entities
            return []
        except Exception as e:
            self.logger.log(f"Exception when calling ConfigurationsApi->get_configurations: {e}", "error")
            return []

    def find_or_create_configuration(self, project_code: str, config_value: ConfigurationValue) -> Union[int, None]:
        """Find existing configuration or create new one if createIfNotExists is True"""
        try:
            configurations = self.get_configurations(project_code)
            
            # Search for existing configuration
            for group in configurations:
                if hasattr(group, 'configurations'):
                    for config in group.configurations:
                        # API returns configurations with 'title' field, not 'name' and 'value'
                        # We need to match group.title with config_value.name and config.title with config_value.value
                        config_title = config.title if hasattr(config, 'title') else 'No title'
                        group_title = group.title if hasattr(group, 'title') else 'No title'
                        
                        if (group_title == config_value.name and config_title == config_value.value):
                            return config.id
            
            # Configuration not found
            if not self.config.testops.configurations.create_if_not_exists:
                return None
            
            # Create new configuration
            # First, try to find existing group or create new one
            group_id = None
            for group in configurations:
                if hasattr(group, 'title') and group.title == config_value.name:
                    group_id = group.id
                    break
            
            if group_id is None:
                # Create new group
                group_create = ConfigurationGroupCreate(title=config_value.name)
                group_response = ConfigurationsApi(self.client).create_configuration_group(
                    code=project_code,
                    configuration_group_create=group_create,
                    _request_timeout=self.config.testops.api.timeout
                )
                group_id = group_response.result.id
            
            # Create configuration in the group
            config_create = ConfigurationCreate(
                title=config_value.value,
                group_id=group_id
            )
            config_response = ConfigurationsApi(self.client).create_configuration(
                code=project_code,
                configuration_create=config_create,
                _request_timeout=self.config.testops.api.timeout
            )
            config_id = config_response.result.id
            return config_id
            
        except Exception as e:
            self.logger.log(f"Error at finding/creating configuration {config_value.name}={config_value.value}: {e}", "error")
            return None

    def complete_run(self, project_code: str, run_id: int) -> None:
        api_runs = RunsApi(self.client)
        self.logger.log_debug(f"Completing run {run_id}")
        timeout = self.config.testops.api.timeout

        # The status is re-read on every attempt, so a retry after a lost
        # response finds the run completed instead of completing it twice.
        def complete() -> bool:
            run = api_runs.get_run(project_code, run_id, _request_timeout=timeout).result
            if run.status == 1:
                return False
            api_runs.complete_run(project_code, run_id, _request_timeout=timeout)
            return True

        try:
            completed_now = self._with_retry(complete)
        except Exception as e:
            self.logger.log(f"Error at completing run {run_id}: {e}", "error")
            raise ReporterException(e)
        if completed_now:
            self.logger.log(f"Test run link: {self.web}/run/{project_code}/dashboard/{run_id}", "info")
        else:
            self.logger.log_debug(f"Run {run_id} already completed")

    def _upload_attachment(self, project_code: str, attachment: Union[Attachment, List[Attachment]]) -> List[Attachmentupload]:
        """
        Upload one or multiple attachments to Qase TestOps with batching support.
        
        The method automatically groups attachments into batches respecting the following limits:
        - Up to 32 MB per file
        - Up to 128 MB per single request
        - Up to 20 files per single request
        
        :param project_code: project code
        :param attachment: single attachment or list of attachments
        :return: list of uploaded attachment data
        """
        # Normalize input to list
        attachments = attachment if isinstance(attachment, list) else [attachment]
        
        if not attachments:
            return []
        
        # Constants for upload limits
        MAX_FILE_SIZE = 32 * 1024 * 1024  # 32 MB in bytes
        MAX_REQUEST_SIZE = 128 * 1024 * 1024  # 128 MB in bytes
        MAX_FILES_PER_REQUEST = 20
        
        # Prepare attachments with size information
        attachments_with_size = []
        for att in attachments:
            try:
                # Get file data to check size
                file_tuple = att.get_for_upload()
                file_data = file_tuple[1]  # Get file data (second element of tuple)
                file_size = len(file_data)
                
                # Check individual file size limit
                if file_size > MAX_FILE_SIZE:
                    self.logger.log(
                        f"Attachment {att.file_name} ({file_size / 1024 / 1024:.2f} MB) exceeds "
                        f"maximum file size limit of 32 MB. Skipping.",
                        "error"
                    )
                    continue
                
                attachments_with_size.append((att, file_size))
            except Exception as e:
                self.logger.log(f"Error preparing attachment {att.file_name}: {e}", "error")
                continue
        
        if not attachments_with_size:
            return []
        
        # Group attachments into batches
        batches = []
        current_batch = []
        current_batch_size = 0
        
        for att, file_size in attachments_with_size:
            # Check if adding this file would exceed limits
            would_exceed_size = current_batch_size + file_size > MAX_REQUEST_SIZE
            would_exceed_count = len(current_batch) >= MAX_FILES_PER_REQUEST
            
            if would_exceed_size or would_exceed_count:
                # Start a new batch
                if current_batch:
                    batches.append(current_batch)
                current_batch = [att]
                current_batch_size = file_size
            else:
                # Add to current batch
                current_batch.append(att)
                current_batch_size += file_size
        
        # Add the last batch if it has items
        if current_batch:
            batches.append(current_batch)
        
        # Upload batches
        all_uploaded = []
        attach_api = AttachmentsApi(self.client)
        
        for batch_idx, batch in enumerate(batches, 1):
            try:
                self.logger.log_debug(
                    f"Uploading batch {batch_idx}/{len(batches)} with {len(batch)} file(s) "
                    f"for project {project_code}"
                )
                
                # Prepare files for upload
                files_for_upload = [att.get_for_upload() for att in batch]

                # The timeout is what keeps a stalled connection from blocking
                # the reporter thread forever: without it urllib3 waits
                # indefinitely, no exception is ever raised, and the retry below
                # never gets a chance to run.
                #
                # Unlike results, an attachment carries no idempotency key, so a
                # retry whose first response was lost can leave an unreferenced
                # file behind. That is cheaper than the alternative: the whole
                # batch of results these attachments belong to going nowhere.
                response = None

                def upload_batch():
                    nonlocal response
                    response = attach_api.upload_attachment(
                        project_code,
                        file=files_for_upload,
                        _request_timeout=self.config.testops.api.timeout
                    )

                send_with_retry(
                    upload_batch,
                    attempts=self.config.testops.api.retries,
                    backoff=self.config.testops.api.retry_backoff,
                    logger=self.logger,
                )

                if response.result:
                    all_uploaded.extend(response.result)
                    self.logger.log_debug(
                        f"Successfully uploaded batch {batch_idx}/{len(batches)}: "
                        f"{len(response.result)} file(s)"
                    )
                else:
                    self.logger.log(
                        f"Batch {batch_idx}/{len(batches)} upload returned no results",
                        "error"
                    )
                    
            except Exception as e:
                self.logger.log(
                    f"Error uploading batch {batch_idx}/{len(batches)}: {e}",
                    "error"
                )
                # Continue with next batch even if one fails
                continue
        
        return all_uploaded

    def create_test_run(self, project_code: str, title: str, description: str, plan_id=None,
                        environment_id=None, tags=None, external_link=None) -> str:
        # testops_multi passes per-project values; None means the global ones.
        if tags is None:
            tags = self.config.testops.run.tags
        if external_link is None:
            external_link = self.config.testops.run.external_link

        # Process configurations
        configuration_ids = []
        
        if self.config.testops.configurations and self.config.testops.configurations.values:
            for config_value in self.config.testops.configurations.values:
                config_id = self.find_or_create_configuration(project_code, config_value)
                if config_id:
                    configuration_ids.append(config_id)
        
        kwargs = dict(
            title=title,
            description=description,
            environment_id=(int(environment_id) if environment_id else None),
            plan_id=(int(plan_id) if plan_id else plan_id),
            is_autotest=True,
            start_time=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            tags=tags
        )
        
        # Add configurations if any found
        if configuration_ids:
            kwargs['configurations'] = configuration_ids
        
        try:
            run_create = RunCreate(**{k: v for k, v in kwargs.items() if v is not None})
            # A run has no idempotency key: retry only when the server
            # certainly rejected the request, or a lost response duplicates it.
            result = self._with_retry(
                lambda: RunsApi(self.client).create_run(
                    code=project_code,
                    run_create=run_create,
                    _request_timeout=self.config.testops.api.timeout
                ),
                retry_if=is_rejected_before_processing,
            )

            run_id = result.result.id
            
            # Update external link if configured
            if external_link and run_id:
                self.update_external_link(project_code, run_id, external_link)

            return run_id

        except Exception as e:
            self.logger.log(f"Error at creating test run: {e}", "error")
            raise ReporterException(e)

    def check_test_run(self, project_code: str, run_id: int) -> bool:
        api_runs = RunsApi(self.client)
        run = self._with_retry(lambda: api_runs.get_run(
            code=project_code, id=run_id, _request_timeout=self.config.testops.api.timeout
        ))
        if run.result.id:
            return True
        return False

    def enable_public_report(self, project_code: str, run_id: int) -> str:
        """
        Enable public report for a test run and return the public link
        
        :param project_code: project code
        :param run_id: test run id
        :return: public report link or None if failed
        """
        try:
            self.logger.log_debug(f"Enabling public report for run {run_id}")
            api_runs = RunsApi(self.client)
            
            # Create RunPublic object with status=True
            run_public = RunPublic(status=True)
            
            # Call the API to enable public report
            response = self._with_retry(lambda: api_runs.update_run_publicity(
                project_code, run_id, run_public,
                _request_timeout=self.config.testops.api.timeout
            ))
            
            # Extract the public URL from response
            if response.result and response.result.url:
                public_url = response.result.url
                self.logger.log_debug(f"Public report enabled for run {run_id}: {public_url}")
                return public_url
            else:
                self.logger.log_debug(f"Public report enabled for run {run_id} but no URL returned")
                return None
                
        except Exception as e:
            self.logger.log(f"Error at enabling public report for run {run_id}: {e}", "error")
            return None

    def update_external_link(self, project_code: str, run_id: int, external_link=None):
        """Update external link for a test run"""
        try:
            from qase.api_client_v1.models.runexternal_issues import RunexternalIssues
            from qase.api_client_v1.models.runexternal_issues_links_inner import RunexternalIssuesLinksInner
            
            if external_link is None:
                external_link = self.config.testops.run.external_link
            api_type = external_link.to_api_type()
            
            run_external_issues = RunexternalIssues(
                type=api_type,
                links=[
                    RunexternalIssuesLinksInner(
                        run_id=run_id,
                        external_issue=external_link.link
                    )
                ]
            )
            
            self._with_retry(lambda: RunsApi(self.client).run_update_external_issue(
                code=project_code,
                runexternal_issues=run_external_issues,
                _request_timeout=self.config.testops.api.timeout
            ))
            
            self.logger.log(f"External link updated for run {run_id}: {external_link.link}", "debug")
            
        except Exception as e:
            self.logger.log(f"Error at updating external link: {e}", "error")

    def __should_skip_attachment(self, attachment, result):
        if (self.config.framework.playwright.video == Video.failed and
                result.execution.status != 'failed' and
                attachment.file_name == 'video.webm'):
            return True
        if (self.config.framework.playwright.trace == Trace.failed and
                result.execution.status != 'failed' and
                attachment.file_name == 'trace.zip'):
            return True
        return False

    def send_results(self, project_code: str, run_id: str, results: []) -> None:
        raise NotImplementedError("use ApiV2Client instead")
