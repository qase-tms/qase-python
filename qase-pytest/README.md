# [Qase TestOps](https://qase.io) Pytest Reporter

[![PyPI version](https://img.shields.io/pypi/v/qase-pytest?style=flat-square)](https://pypi.org/project/qase-pytest/)
[![PyPI downloads](https://img.shields.io/pypi/dm/qase-pytest?style=flat-square)](https://pypi.org/project/qase-pytest/)
[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg?style=flat-square)](https://www.apache.org/licenses/LICENSE-2.0)

Qase Pytest Reporter enables seamless integration between your Pytest tests and [Qase TestOps](https://qase.io), providing automatic test result reporting, test case management, and comprehensive test analytics.

## Features

- Link automated tests to Qase test cases by ID
- Auto-create test cases from your test code
- Report test results with rich metadata (fields, attachments, steps)
- Support for parameterized tests
- Multi-project reporting support
- Flexible configuration (file, environment variables, CLI)
- Attaches Playwright videos and traces when pytest-playwright records them

## Installation

```sh
pip install qase-pytest
```

## Quick Start

**1. Create `qase.config.json` in your project root:**

```json
{
  "mode": "testops",
  "testops": {
    "project": "YOUR_PROJECT_CODE",
    "api": {
      "token": "YOUR_API_TOKEN",
      "host": "qase.io"
    }
  }
}
```

If your workspace is on the EU cluster (you open Qase at `app-eu.qase.io`), set `host` to `eu.qase.io`. The default, `qase.io`, is the US cluster.

**2. Add Qase ID to your test:**

```python
from qase.pytest import qase

@qase.id(1)
def test_example():
    assert True
```

**3. Run your tests:**

```sh
pytest
```

## Upgrading

For migration guides between major versions, see [Upgrade Guide](docs/UPGRADE.md).

## Configuration

The reporter is configured via (in order of priority):

1. **CLI options** (`--qase-*`, highest priority)
2. **Environment variables** (`QASE_*`)
3. **Config file** (`qase.config.json`)

### Minimal Configuration

| Option | Environment Variable | CLI Option | Description |
|--------|---------------------|------------|-------------|
| `mode` | `QASE_MODE` | `--qase-mode` | Set to `testops` to enable reporting |
| `testops.project` | `QASE_TESTOPS_PROJECT` | `--qase-testops-project` | Your Qase project code |
| `testops.api.token` | `QASE_TESTOPS_API_TOKEN` | `--qase-testops-api-token` | Your Qase API token |
| `testops.api.host` | `QASE_TESTOPS_API_HOST` | `--qase-testops-api-host` | `qase.io` (US cluster, the default) or `eu.qase.io` (EU cluster). Required if your workspace is on the EU cluster |

### Example `qase.config.json`

```json
{
  "mode": "testops",
  "fallback": "report",
  "testops": {
    "project": "YOUR_PROJECT_CODE",
    "api": {
      "token": "YOUR_API_TOKEN",
      "host": "qase.io"
    },
    "run": {
      "title": "Pytest Automated Run"
    },
    "batch": {
      "size": 100
    }
  },
  "report": {
    "driver": "local",
    "connection": {
      "local": {
        "path": "./build/qase-report",
        "format": "json"
      }
    }
  },
  "framework": {
    "pytest": {
      "captureLogs": true
    }
  }
}
```

> **Full configuration reference:** See [qase-python-commons](../qase-python-commons/README.md) for all available options including logging, status mapping, execution plans, and more.

## Usage

### Link Tests with Test Cases

Associate your tests with Qase test cases using test case IDs:

```python
from qase.pytest import qase

# Single ID
@qase.id(1)
def test_single_id():
    assert True

# Multiple IDs
@qase.id([2, 3])
def test_multiple_ids():
    assert True
```

### Add Metadata

Enhance your tests with additional information:

```python
from qase.pytest import qase

@qase.id(1)
@qase.title("User Login Test")
@qase.suite("Authentication")
@qase.fields(
    ("severity", "critical"),
    ("priority", "high"),
    ("layer", "e2e"),
    ("description", "Verify user can log in with valid credentials"),
    ("preconditions", "User account exists in the system"),
)
def test_user_login():
    assert True
```

### Ignore Tests

Exclude specific tests from Qase reporting (test still runs, but results are not sent):

```python
from qase.pytest import qase

@qase.ignore()
def test_not_reported():
    assert True
```

### Test Result Statuses

| Pytest Result | Qase Status |
|---------------|-------------|
| Passed | `passed` |
| Failed in the test body (any exception) | `failed` |
| Error in setup or teardown (fixtures) | `invalid` |
| Skipped | `skipped` |

### Attachments

Attach files, screenshots, and logs to test results:

```python
from qase.pytest import qase

def test_with_attachments():
    # Attach file from path
    qase.attach("/path/to/file.txt")

    # Attach with custom MIME type
    qase.attach(("/path/to/file.json", "application/json"))

    # Attach content from memory
    qase.attach((b"screenshot data", "image/png", "screenshot.png"))

    assert True
```

### Playwright

If a test uses the `page` fixture from pytest-playwright and you run pytest with its `--video` or `--tracing` option (any value except `off`), the reporter attaches the `video.webm` and `trace.zip` files that pytest-playwright saves to its `--output` directory (`test-results` by default). These options are read from the pytest command line only; they cannot be set in the Qase config.

### Test Steps

Define test steps for detailed reporting:

```python
from qase.pytest import qase

@qase.step("Open login page")
def open_login():
    pass

@qase.step("Enter credentials")
def enter_credentials(username, password):
    pass

def test_login():
    open_login()
    enter_credentials("user", "pass")

    # Inline step with context manager
    with qase.step("Click login button"):
        pass
```

> For detailed usage examples, see the [Usage Guide](docs/usage.md).

## Running Tests

### Basic Execution

```sh
pytest
```

### With CLI Options

```sh
pytest \
    --qase-mode=testops \
    --qase-testops-project=PROJ \
    --qase-testops-api-token=your_token
```

### With Environment Variables

```sh
export QASE_MODE=testops
export QASE_TESTOPS_PROJECT=PROJ
export QASE_TESTOPS_API_TOKEN=your_token
export QASE_TESTOPS_API_HOST=qase.io  # eu.qase.io for the EU cluster
pytest
```

### With Existing Test Run

```sh
pytest --qase-testops-run-id=123
```

### With Test Plan

```sh
pytest --qase-testops-plan-id=456
```

Only tests linked to a case in the plan run; tests without a Qase ID are not run. Plan selection works only in `testops` mode.

## Requirements

- Python >= 3.9
- pytest >= 7.0.0

## Documentation

| Guide | Description |
|-------|-------------|
| [Usage Guide](docs/usage.md) | Complete usage reference with all decorators and options |
| [Attachments](docs/ATTACHMENTS.md) | Adding screenshots, logs, and files to test results |
| [Steps](docs/STEPS.md) | Defining test steps for detailed reporting |
| [Parameters](docs/PARAMETERS.md) | Working with parameterized tests |
| [Multi-Project Support](docs/MULTI_PROJECT.md) | Reporting to multiple Qase projects |
| [Upgrade Guide](docs/UPGRADE.md) | Migration guide for breaking changes |

## Examples

See the [examples directory](../examples/) for complete working examples.

## License

Apache License 2.0. See [LICENSE](../LICENSE) for details.

## Using with pytest-bdd

If `pytest-bdd` is installed alongside `qase-pytest`, Gherkin scenarios
are reported with full step hierarchy automatically — no manual
`qase.step()` instrumentation required.

### Feature file

```gherkin
Feature: Login

  @qase.id=42 @qase.suite=Login.Smoke
  Scenario: Successful login
    Given the user is on the login page
    When the user enters valid credentials
    Then the user should see the dashboard
```

### Test module

```python
from pytest_bdd import scenarios

scenarios("features/login.feature")
```

Scenario name becomes the test title, the Feature becomes the parent suite,
each step is captured with its Given/When/Then keyword. You can still
use `with qase.step("..."):` inside a step function to add nested
sub-steps — they will appear as children of the Gherkin step.

### Recognized scenario tags

Place tags on the `Scenario` line so they reach the plugin via
`scenario.tags`:

| Tag | Effect |
| --- | --- |
| `@qase.id=123` | Link to test case 123 |
| `@qase.id=123,124` | Link to multiple test cases |
| `@qase.project_id.CODE=1,2` | Multi-project link |
| `@qase.ignore` | Exclude the scenario from reporting (it still runs) |
| `@qase.muted` | Report the result as muted: it does not affect the test run status |
| `@qase.suite=A.B.C` | Override suite (dot for nesting) |
| `@qase.severity=critical` | Set severity field |
| `@qase.priority=high` | Set priority field |
| `@qase.layer=e2e` | Set layer field |
| Any other tag | Stored as a free tag on the result |

### Versions

Tested with `pytest-bdd >= 7.0, < 9.0`. `pytest-bdd-ng` is expected to
work but is not officially tested.
