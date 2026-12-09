# qase-robotframework 7.0.3

## Bug fixes

- pabot in `testops_multi` mode: every process reports into the run of each project. The first process passed the run ids to the others in a format they could not read, so only its own results were reported and the others logged `set_run_id() missing 1 required positional argument`.
- pabot in `report` mode no longer waits 300 s per process, and `run.json` holds the results of every process. The first process wrote no run file, so the others waited for it, and the report was built before they finished.
- A pabot process that starts after the last one handed out has finished no longer waits 300 s and drops its results. The run file was removed when that last process finished, so a later process never found it. The run file now lives in `<outputdir>/pabot_results/qase.run`, which pabot clears at the start of every run, and is not removed during the run.

# qase-robotframework 7.0.2

## Bug fixes

- `--variable QASE_*` options are applied, as the README and usage guide show. Before, they were ignored, so `robot --variable QASE_MODE:testops ...` ran with the reporter off. Environment variables still take precedence over `--variable`, and `--variable` takes precedence over `qase.config.json`. Only options given on the command line are read: values passed through `robot.run()` or a variable file are not.

# qase-robotframework 7.0.1

## Bug fixes

- Fixed lost results in `report` mode when running a directory with several suites. The run was started again for every suite, and in `report` mode each start cleared the results already written, so only the last suites ended up in the report. In `testops` mode this also cost an extra API call per suite. The run is now started once, for the top-level suite.
- Fixed tests reported under another file's suite. Tests were matched to their suite path by name and line number, so two tests with the same name on the same line in different files (for example, `Login` in `auth/login.robot` and `billing/login.robot`) could end up in the same suite with the same signature.
- `pabot` processes no longer hang when the first process fails to create the test run. They used to wait for the run ID in a busy loop with no timeout. They now poll for up to 5 minutes, then log an error and continue.
- Keywords tagged with `qase.params` or `qase.fields` that run in a Suite Setup or Suite Teardown no longer fail before the first test or change the result of the previous test.

# qase-robotframework 7.0.0

## Breaking changes

- Failure status is now derived from `[Setup]`/`[Teardown]` keyword results instead of guessed by matching keywords (`assert`, `should`, `equal`, ...) against the error message. That heuristic missed even the idiomatic case: `Should Be Equal` fails with a message like `"1 != 2"`, which matches none of the old keywords, so a textbook assertion failure was reported as `invalid`. The reporter now checks `result.setup.failed` / `result.teardown.failed` directly; a teardown failure never overwrites an already-failed test body's status. ([#511](https://github.com/qase-tms/qase-python/issues/511))

  | Failure phase | Old status (guessed from error message) | New status (from `[Setup]`/`[Teardown]` result) |
  |---|---|---|
  | Test body fails with what looks like an assertion (message contains `assert`/`should`/`equal`/...) | `failed` (in practice, rarely — see above) | `failed` |
  | Test body fails with anything else (custom keyword failure, `Fail`, framework error text) | `invalid` — wrong | `failed` |
  | `[Setup]` fails | `invalid`, unless the message happened to match a keyword, in which case `failed` — inconsistent | `invalid` |
  | `[Teardown]` fails, test body already passed | `invalid` only if the message matched a keyword — inconsistent | `invalid` |
  | `[Teardown]` fails, test body already failed | status decided purely by whichever message happened to match | test body's status wins — the real failure is never downgraded |

  If your suite relies on the old behaviour, review any downstream logic (dashboards, defect linking, status filters) that branches on `invalid` vs `failed`.

# qase-robotframework 6.0.0

## Breaking changes

- Robot Framework suite hierarchy is now preserved when reporting to Qase. Previously the reporter registered only the deepest (leaf) suite, so a test under `Tests > Account > Login` ended up in a flat `Login` suite in Qase. The reporter now sends the full nested path. Existing projects whose Qase suites were created against the old flattened behaviour may see test cases land in a new nested suite tree on the next run, which can result in duplicates or breakage of any manual reorganisation. Review your project's suite layout before upgrading. ([#486](https://github.com/qase-tms/qase-python/issues/486))

# qase-robotframework 5.1.0

## What's new

- Added support for test-level tags using the `qase.tags:tag1,tag2` tag. Multiple tag entries are accumulated.

# qase-robotframework 5.0.1

## What's new

- Fixed deprecation warning `'robot.result.Return.args' is deprecated and will be removed in Robot Framework 8.0` by accessing `args` only on `Keyword` result objects and using `values` for all other body element types (`Return`, `For`, `ForIteration`, `While`, `Group`, `IfBranch`, `Try`, `TryBranch`, `Var`, `Continue`, `Break`, `Error`).
- Updated `qase-python-commons` dependency to version `~=5.0.3`.

# qase-robotframework 5.0.0

## What's new

- Added support for multi-project reporting. You can now send test results to multiple Qase projects simultaneously. More information about multi-project reporting can be found in the [docs](docs/usage.md#multi-project-support).

# qase-robotframework 4.0.8

## What's new

- Updated the `qase-python-commons` dependency to the latest version.

# qase-robotframework 4.0.7

## What's new

- Fixed an issue with handling steps which contains variables.

# qase-robotframework 4.0.6

## What's new

- Using not deprecated `args` attribute for `For` and `ForIteration` objects.

# qase-robotframework 4.0.5

## What's new

- Fixed an issue with handling steps which contains arguments.

# qase-robotframework 4.0.4

## What's new

- Added support input data for Gherkin steps.

# qase-robotframework 4.0.3

## Bug fixes

- Fixed filelock dependency compatibility issue with modern tox versions. Changed filelock requirement from `~=3.12.2` to `>=3.12.2` to support newer versions required by tox>=4.26.0 and tox-uv. This resolves dependency conflicts when using modern development tools.

# qase-robotframework 4.0.2

## What's new

- Added support for logging configuration. More information about logging configuration can be found in the [docs](../qase-python-commons/docs/LOGGING.md).

# qase-robotframework 4.0.1

## What's new

- Added support for status mapping. More information about status mapping can be found in the [docs](../qase-python-commons/docs/STATUS_MAPPING.md).

# qase-robotframework 4.0.0

## What's new

- Unsupport Python 3.7 and 3.8. Support Python 3.9, 3.10, 3.11, 3.12, 3.13.
- Updated the `qase-python-commons` dependency to the latest version.
- 
# qase-robotframework 3.4.6

## What's new

- Added support for parameters in user keywords.
- Added support for fields in user keywords.

# qase-robotframework 3.4.5

## What's new

- Improved test failure status handling
- Enhanced error classification to distinguish assertion errors from other failures
- Assertion errors (containing keywords like 'assert', 'AssertionError', 'expect', 'should', 'must', 'equal', 'not equal') now map to `failed` status
- Non-assertion errors (setup failures, exceptions, etc.) now map to `invalid` status
- Updated dependency on qase-python-commons to version 3.5.5

## Migration Guide

The listener now provides more accurate test result reporting by distinguishing between:
- `failed`: Test failed due to assertion error (test logic issue)
- `invalid`: Test failed due to non-assertion error (infrastructure/setup issue)

This change provides better insights into test failures and helps identify whether issues are related to test logic or infrastructure problems.

# qase-robotframework 3.4.4

## What's new

- Added support for test run configurations. You can now specify configurations when creating test runs.
- Configurations can be specified in `qase.config.json` or environment variables.
- Support for automatic creation of configurations if they don't exist (controlled by `createIfNotExists` option).

Example configuration:
```json
{
  "testops": {
    "configurations": {
      "values": [
        {
          "name": "browser",
          "value": "chrome"
        },
        {
          "name": "environment", 
          "value": "staging"
        }
      ],
      "createIfNotExists": true
    }
  }
}
```

Environment variable format: `QASE_TESTOPS_CONFIGURATIONS_VALUES="browser=chrome,environment=staging"`

# qase-robotframework 3.4.3

## What's new

- Added support for test run tags.
- Added support for excluding parameters from test results.

# qase-robotframework 3.4.4

## What's new

- Added support for test run configurations. You can now specify configurations when creating test runs.
- Configurations can be specified in `qase.config.json` or environment variables.
- Support for automatic creation of configurations if they don't exist (controlled by `createIfNotExists` option).

Example configuration:
```json
{
  "testops": {
    "configurations": {
      "values": [
        {
          "name": "browser",
          "value": "chrome"
        },
        {
          "name": "environment", 
          "value": "staging"
        }
      ],
      "createIfNotExists": true
    }
  }
}
```

Environment variable format: `QASE_TESTOPS_CONFIGURATIONS_VALUES="browser=chrome,environment=staging"`

# qase-robotframework 3.4.2

## What's new

Fixed an issue with handling steps that include conditional execution logic, ensuring correct structure and reporting.

# qase-robotframework 3.4.1

## What's new

Fixed an issue with handling steps that contain IF/ELSE sections. Conditional logic is now properly parsed and
represented in test cases.

# qase-robotframework 3.4.0

## What's new

- Updated core package to the latest supported versions.
- Improved logic for handling multiple QaseID values in test results.
- Removed `useV2` configuration option. The reporter now always uses API v2 for sending results.

# qase-robotframework 3.3.2

## What's new

- Logging of host system details to improve debugging and traceability.
- Output of installed packages in logs for better environment visibility.

# qase-robotframework 3.3.1

## What's new

Resolved an issue where `execution.start time` could be set incorrectly, leading to validation errors.

# qase-robotframework 3.3.0

## What's new

Added support for specifying multiple test case IDs for a single automated test, improving test case association and
traceability.

```robotframework
Example Test
    [Documentation]    Example test
    [Tags]  q-10     Q-20
    ${result}=         subtraction  5   3
    Should Be Equal    ${result}    2
```

# qase-robotframework 3.2.4

## What's new

1. Fixed handling of test steps with the `Message` type to ensure proper processing.
2. Resolved an issue with attachment handling, enabling correct attachment uploads.

# qase-robotframework 3.2.3

## What's new

Fixed an issue with Pabot
Resolved an issue where test runs were sometimes duplicated or test executions failed to complete under certain
conditions.

# qase-robotframework 3.2.2

## What's new

Support `qase.params` tag. You can specify the params that you want to send to Qase.

```robotframework
*** Variables ***
${var1}            1
${var2}            1
${var3}            2

*** Test Cases ***
Simple test
    [Arguments]    ${var1}    ${var2}   ${var3}
    [Tags]     qase.params:[var1, var2]
    Should Be Equal As Numbers    ${var1}    ${var2}
    Should Be Equal As Numbers    ${var3}    ${var3} 
```

Only `var1` and `var2` will be sent to Qase.

# qase-robotframework 3.2.1

## What's new

Support new version of qase-python-commons

# qase-robotframework 3.2.0

## What's new

Minor release that includes all changes from beta versions 3.2.0b.

Support `pabot` library. If you use the `pabot` library to run tests in parallel, the reporter will send the results

# qase-robotframework 3.2.0b3

## What's new

Improve handling of nested steps in the Robot Framework listener.

For example, if the test has the following structure:

```robotframework
Formatted Return
    RETURN  ${value}
```

Previously, the `RETURN` keyword was presented as `RETURN` in the Qase test run.
Now, the keyword is presented as `RETURN  ${value}`.

# qase-robotframework 3.2.0b2

## What's new

Fix an issue with nested steps in the Robot Framework listener.

# qase-robotframework 3.2.0b1

## What's new

- Migrate the listener to the `ROBOT_LISTENER_API_VERSION` version 3.
- Support a selective execution of tests by Qase ID.
  If the plan id is specified, the reporter will send the results only for the tests that are in the plan.

# qase-robotframework 3.1.2

## What's new

Support `qase.fields` tag. You can specify the fields that you want to send to Qase.

```robotframework
Simple test
    [Tags]     qase.fields:{ "suite": "my suite", "description": "It is simple test" }
    Should Be Equal As Numbers    1    1
```

# qase-robotframework 3.1.1

## What's new

Minor release that includes all changes from beta versions 3.1.1b.

Support `qase.ignore` tag. If the test has the `qase.ignore` tag, the reporter will not send the result to Qase.

```robotframework
Simple test
    [Tags]     qase.ignore
    Should Be Equal As Numbers    1    1
```

# qase-robotframework 3.1.1b2

## What's new

Fixed the issue:

```log
Calling method 'end_test' of listener 'qase.robotframework.Listener' failed: IndexError: list index out of range
```

# qase-robotframework 3.1.1b1

## What's new

Add support `robotframework-tidy` to the reporter.
The reporter will ignore `IF`, `ELSE IF`, `ELSE`, and `END` keywords.

# qase-robotframework 3.1.0

## What's new

Minor release that includes all changes from beta versions 3.1.0b.

# qase-robotframework 3.1.0b3

## What's new

Added the ability to attach attachments to step implementations.

```python
from qase.robotframework.method import qase


def step01(a: int, b: int):
    qase.attach("/some_path/file.xml")
    qase.attach((str.encode("This is a simple string attachment"), "text/plain", "simple.txt"))
    return str(a + b)
```

# qase-robotframework 3.1.0b1

## What's new

Implemented a method that constructs a signature for each test result.
It takes the file path, suites, qase IDs, and parameters.

# qase-robotframework@3.0.0

## What's new

The first release in the 3.0.x series of the Robot Framework reporter.

# qase-robotframework@3.0.0b4

## What's new

The reporter will now extract the Qase ID after ending the test, not before.

# qase-robotframework@3.0.0b3

## What's new

Fixed the issue:

```log
AttributeError: 'Result' object has no attribute 'case'
```

Renamed the internal package from `qaseio` to `qase`.

# qase-robotframework@3.0.0b2

## What's new

Fixed an issue with unsupported step status. If the step is `skipped`, mark such a step as `blocked` in the Qase test
run.
