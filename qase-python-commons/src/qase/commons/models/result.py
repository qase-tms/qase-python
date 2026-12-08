import time
import uuid

from typing import Type, Optional, Union, Dict, List
from .basemodel import BaseModel
from .step import Step
from .attachment import Attachment
from .relation import Relation
from .. import QaseUtils


class Field(BaseModel):
    def __init__(self,
                 name: str,
                 value: Union[str, list]):
        self.name = name
        self.value = value


class Execution(BaseModel):
    def __init__(self,
                 status: Optional[str] = None,
                 end_time: int = 0,
                 duration: int = 0,
                 stacktrace: Optional[str] = None,
                 thread: Optional[str] = None
                 ):
        self.start_time = QaseUtils.get_real_time()
        self.status = status
        self.end_time = end_time
        self.duration = duration
        self.stacktrace = stacktrace
        # Computed per result: a default argument is evaluated once at import.
        self.thread = thread if thread is not None else QaseUtils.get_thread_name()

    def set_status(self, status: Optional[str]):
        if status is None:
            self.status = status
            return
        
        # Convert to lowercase for validation
        status_lower = status.lower()
        if status_lower in ['passed', 'failed', 'skipped', 'untested', 'invalid', 'disabled', 'blocked']:
            self.status = status_lower
        else:
            raise ValueError('Step status must be one of: passed, failed, skipped, untested, invalid, disabled, blocked')

    def get_status(self):
        return self.status

    def complete(self):
        self.end_time = QaseUtils.get_real_time()
        self.duration = (int)((self.end_time - self.start_time) * 1000)


class Request(BaseModel):
    def __init__(self,
                 method: str,
                 url: str,
                 status: int,
                 request_headers: Dict[str, str],
                 request_body: str,
                 response_headers: Dict[str, str],
                 response_body: str):
        self.method = method
        self.url = url
        self.status = status
        self.request_headers = request_headers
        self.request_body = request_body
        self.response_headers = response_headers
        self.response_body = response_body


class Result(BaseModel):
    def __init__(self, title: str, signature: str) -> None:
        self.id: str = str(uuid.uuid4())
        self.title: str = title
        self.signature: str = signature
        self.testops_ids: Optional[List[int]] = None
        self.testops_project_mapping: Optional[Dict[str, List[int]]] = None
        self.execution: Type[Execution] = Execution()
        self.fields: Dict[Type[Field]] = {}
        self.attachments: List[Attachment] = []
        self.steps: List[Type[Step]] = []
        self.params: Optional[dict] = {}
        self.param_groups: Optional[List[List[str]]] = []
        self.relations: Type[Relation] = None
        self.muted: bool = False
        self.message: Optional[str] = None
        self.tags: List[str] = []

    def add_message(self, message: str) -> None:
        self.message = message

    def add_tag(self, tag: str) -> None:
        if tag and tag not in self.tags:
            self.tags.append(tag)

    def add_tags(self, tags: List[str]) -> None:
        for tag in tags:
            self.add_tag(tag)
        self._sync_tags_to_fields()

    def _sync_tags_to_fields(self) -> None:
        if self.tags:
            existing_str = self.fields.get("tags", "")
            existing = [t.strip() for t in existing_str.split(",") if t.strip()] if existing_str else []
            all_tags = list(dict.fromkeys(existing + self.tags))
            self.fields["tags"] = ",".join(all_tags)

    def get_tags(self) -> List[str]:
        return self.tags

    def add_field(self, field: Type[Field]) -> None:
        self.fields[field.name] = field.value

    def add_steps(self, steps: List[Type[Step]]) -> None:
        self.steps = QaseUtils().build_tree(steps)

    def add_attachment(self, attachment: Attachment) -> None:
        self.attachments.append(attachment)

    def add_param(self, key: str, value: str) -> None:
        self.params[key] = value

    def add_param_groups(self, values: List[str]) -> None:
        self.param_groups.append(values)

    def set_relation(self, relation: Relation) -> None:
        self.relations = relation

    def get_status(self) -> Optional[str]:
        return self.execution.status

    def get_id(self) -> str:
        return self.id

    def get_title(self) -> str:
        return self.title

    def get_field(self, name: str) -> Optional[Type[Field]]:
        if name in self.fields:
            return self.fields[name]
        return None

    def get_testops_ids(self) -> Optional[List[int]]:
        return self.testops_ids

    def set_testops_project_mapping(self, project_code: str, testops_ids: List[int]) -> None:
        """
        Set testops IDs for a specific project.
        
        :param project_code: Code of the project
        :param testops_ids: List of test case IDs for this project
        """
        if self.testops_project_mapping is None:
            self.testops_project_mapping = {}
        self.testops_project_mapping[project_code] = testops_ids

    def get_testops_project_mapping(self) -> Optional[Dict[str, List[int]]]:
        """
        Get the complete project mapping.
        
        :return: Dictionary mapping project codes to lists of test case IDs
        """
        return self.testops_project_mapping

    def get_testops_ids_for_project(self, project_code: str) -> Optional[List[int]]:
        """
        Get testops IDs for a specific project.
        
        :param project_code: Code of the project
        :return: List of test case IDs for the project, or None if not found
        """
        if self.testops_project_mapping is None:
            return None
        return self.testops_project_mapping.get(project_code)

    def get_projects(self) -> List[str]:
        """
        Get list of all project codes from the mapping.
        
        :return: List of project codes
        """
        if self.testops_project_mapping is None:
            return []
        return list(self.testops_project_mapping.keys())

    def get_duration(self) -> int:
        return self.execution.duration
