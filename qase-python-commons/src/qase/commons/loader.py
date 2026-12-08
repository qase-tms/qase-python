from typing import Optional

import certifi
from qase.api_client_v1.api.plans_api import PlansApi
from qase.api_client_v1.api_client import ApiClient
from qase.api_client_v1.configuration import Configuration

from .logger import Logger
from .retry import send_with_retry
from .util.api_host import get_api_url


class TestOpsPlanLoader:
    def __init__(self, api_token, host='qase.io', timeout: Optional[float] = None,
                 logger: Optional[Logger] = None, retries: int = 1, retry_backoff: int = 2):
        configuration = Configuration()
        configuration.api_key['TokenAuth'] = api_token
        configuration.host = get_api_url(host, 'v1')
        configuration.ssl_ca_cert = certifi.where()
        # Retries are done by send_with_retry; see the note in ApiV2Client.
        configuration.retries = 0

        self.client = ApiClient(configuration)
        self.case_list = []
        self.timeout = timeout
        self.logger = logger
        self.retries = retries
        self.retry_backoff = retry_backoff

    def load(self, code: str, plan_id: int) -> list:
        try:
            response = send_with_retry(
                lambda: PlansApi(self.client).get_plan(
                    code=code, id=plan_id, _request_timeout=self.timeout),
                attempts=self.retries,
                backoff=self.retry_backoff,
                logger=self.logger,
            )
            if hasattr(response, 'result'):
                self.case_list = [c.case_id for c in response.result.cases]
                return self.case_list
            raise ValueError("Unable to find given plan")
        except Exception as e:
            message = f"Unable to load test plan {plan_id} for project {code}: {e}"
            if self.logger:
                self.logger.log(message, "error")
            else:
                print(message)
        return []
