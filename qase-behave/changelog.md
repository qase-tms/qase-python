# qase-behave 4.0.3

## Bug fixes

- `@qase.*` tags on a Feature or a Rule apply to its scenarios, as the docs show. They used to be ignored. `@qase.tags` values accumulate, `@qase.fields` merge, and the scenario's own `@qase.id`, `@qase.project_id`, `@qase.suite` and fields take precedence. Test plan selection uses Feature-level IDs too.

# qase-behave 4.0.2

## Bug fixes

- BehaveX workers in `testops_multi` mode read the run of each project created by the first worker. The run ids were passed as a string the other workers could not read.

# qase-behave 4.0.1

## Bug fixes

- Skipped scenarios are now reported as `skipped`. A scenario excluded with `--tags`, or skipped with `scenario.skip()` in a `before_scenario` hook, was reported as `passed`.
- A scenario with an undefined step is now reported as `invalid`; behave counts it as failing. It used to be reported as `skipped`.
- Fixed results lost when a step hook failed. The failing step was sent with the status `invalid`, which the Qase API does not accept for steps, so the whole batch of results containing it was rejected. Steps are now sent as `failed`, and the scenario is still reported as `invalid`.
- A malformed `qase` tag no longer aborts the behave run. Tags such as `@qase.id:abc`, `@qase.id` or `@qase.tags` used to raise an error from the formatter, which stopped the run and left the test run in Qase open with no results. A malformed tag is now skipped with a warning, and the other tags of the scenario still apply. A trailing comma in IDs (`@qase.id:7,`) is accepted.
- `@qase.suite:` values may contain a colon, and tags that only start like a Qase tag (for example `@qase.identifier:x`) are no longer read as case IDs.

# qase-behave 4.0.0

## Breaking changes

- Failure status is now derived from behave's own `hook_failed` signal instead of guessed by matching keywords (`assert`, `should`, `equal`, ...) against the error text. That heuristic was broken for the common case: behave's own failure message is `"Assertion Failed: ..."` (capital A), which never matched the lowercase `'assert'` keyword, so a literal `assert` in a step body was misclassified as `invalid`. Two further gaps are fixed alongside it:
  - If a `before_scenario`/`before_step` hook raised, no steps ran at all and the scenario was silently reported as `passed` (the parser's optimistic default was never corrected, since `result()` is never called when a scenario's steps don't run). It's now reported as `invalid`, unless the scenario had already failed for real (a later `after_scenario` hook failure never downgrades a real step failure).
  - On behave >=1.3, the newer `Status.error`/`Status.hook_error` names weren't in the status-mapping table and silently collapsed to `skipped`; they now route correctly.
  ([#511](https://github.com/qase-tms/qase-python/issues/511))

  | Failure phase | Old status (guessed from exception text) | New status (from behave's hook_failed) |
  |---|---|---|
  | Step body fails with what looks like an assertion (message contains `assert`/`should`/`equal`/...) | `failed` (in practice, almost never — see above) | `failed` |
  | Step body fails with anything else (custom exception, timeout, behave's own `"Assertion Failed: ..."` text) | `invalid` — wrong | `failed` |
  | `before_scenario`/`before_step` hook fails | `passed` (no steps ran) or `invalid`, inconsistently | `invalid` |
  | `after_scenario`/`after_step` hook fails, scenario already passed | `passed` — wrong, hides the failure | `invalid` |
  | `after_scenario`/`after_step` hook fails, scenario already failed | status could be overwritten by the hook's own message | scenario's status and diagnostics are kept untouched — the real failure always wins |

  If your suite relies on the old behaviour, review any downstream logic (dashboards, defect linking, status filters) that branches on `invalid` vs `failed`.

# qase-behave 3.2.0

## What's new

- Added support for [BehaveX](https://github.com/hrcorval/behavex) parallel test execution via `--formatter` flag. BehaveX calls `launch_json_formatter()` with consolidated JSON after all workers complete — scenarios, steps, tags, statuses, and timing are fully reported.
- Added `launch_json_formatter()` method implementing the BehaveX custom formatter interface
- Added `parse_scenario_from_json()` and `parse_step_from_json()` utility functions for mapping BehaveX JSON to Qase models
- Added `filelock` dependency for cross-process run coordination

### BehaveX Usage

```sh
behavex --formatter=qase.behave.formatter:QaseFormatter --parallel-processes=4 features/
```

Configuration via environment variables or `qase.config.json`:

```sh
export QASE_MODE=testops
export QASE_TESTOPS_PROJECT=PROJ
export QASE_TESTOPS_API_TOKEN=your_token
```

### Known Limitations

- `qase.attach()` and `qase.comment()` are not supported in BehaveX mode — tests have already completed when the formatter processes results.
- Configuration is only available via environment variables or `qase.config.json` (behave `--define` options are not passed to the BehaveX formatter).

# qase-behave 3.1.0

## What's new

- Added support for test-level tags using the `@qase.tags:tag1,tag2` Gherkin tag. Feature and scenario tags are accumulated.

# qase-behave 3.0.0

## What's new

- Added support for multi-project reporting. You can now send test results to multiple Qase projects simultaneously. More information about multi-project reporting can be found in the [docs](docs/usage.md#multi-project-support).

# qase-behave 2.0.6

## What's new

- Supported attachments in step level.

# qase-behave 2.0.5

## What's new

- Updated the `qase-python-commons` dependency to the latest version.

# qase-behave 2.0.4

## What's new

- Fixed compatibility with time mocking libraries like `freezegun`. Step timestamps now use real system time instead of mocked time. This prevents "Data is invalid" errors from Qase API. Resolves [#415](https://github.com/qase-tms/qase-python/issues/415).
- Updated dependency on qase-python-commons to version 4.1.2

# qase-behave 2.0.3

## What's new

- Added support for automatic public report link generation.

# qase-behave 2.0.2

## What's new

- Added support for logging configuration. More information about logging configuration can be found in the [docs](../qase-python-commons/docs/LOGGING.md).

# qase-behave 2.0.1

## What's new

- Added support for status mapping. More information about status mapping can be found in the [docs](../qase-python-commons/docs/STATUS_MAPPING.md).

# qase-behave 2.0.0

## What's new

- Unsupport Python 3.7 and 3.8. Support Python 3.9, 3.10, 3.11, 3.12, 3.13.
- Updated the `qase-python-commons` dependency to the latest version.
  
# qase-behave 1.1.7

## What's new

- Added support for updating external link for a test run.
- Updated dependency on qase-python-commons to version 3.5.6.

# qase-behave 1.1.6

## What's new

- Improved test failure status handling
- Enhanced error classification to distinguish assertion errors from other failures
- Assertion errors (containing keywords like 'assert', 'AssertionError', 'expect', 'should', 'must') now map to `failed` status
- Non-assertion errors (setup failures, exceptions, etc.) now map to `invalid` status
- Updated dependency on qase-python-commons to version 3.5.5

## Migration Guide

The formatter now provides more accurate test result reporting by distinguishing between:
- `failed`: Test failed due to assertion error (test logic issue)
- `invalid`: Test failed due to non-assertion error (infrastructure/setup issue)

This change provides better insights into test failures and helps identify whether issues are related to test logic or infrastructure problems.

# qase-behave 1.1.5

## What's new

- Added support for filtering test results by status.

# qase-behave 1.1.4

## What's new

- Added support for test run configurations. You can now specify configurations when creating test runs.
- Configurations can be specified in `qase.config.json`, environment variables, or CLI parameters.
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
CLI parameter format: `--qase-testops-configurations-values="browser=chrome,environment=staging"`

# qase-behave 1.1.3

## What's new

- Added support for file and content attachments to test results using `qase.attach()` method.
- Added support for adding comments to test results using `qase.comment()` method.
- Improved MIME type detection for attachments.
- Updated documentation with examples and usage instructions.

### Attachment Usage

```python
from qase.behave import qase

# Attach a file
qase.attach(file_path="/path/to/file.txt")

# Attach content directly
qase.attach(content="test data", file_name="data.txt")

# Attach binary data
qase.attach(content=b"binary data", file_name="screenshot.png", mime_type="image/png")
```

### Comment Usage

```python
from qase.behave import qase

# Add comments to test results
qase.comment("Test completed successfully")
qase.comment("Debug info: user logged in")
```

# qase-behave 1.1.4

## What's new

- Added support for test run configurations. You can now specify configurations when creating test runs.
- Configurations can be specified in `qase.config.json`, environment variables, or CLI parameters.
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
CLI parameter format: `--qase-testops-configurations-values="browser=chrome,environment=staging"`

# qase-behave 1.1.2

## What's new

- Fixed an issue with the start time of the step execution.

# qase-behave 1.1.1

## What's new

- Added support for test run tags.
- Added support for excluding parameters from test results.

# qase-behave 1.1.0

## What's new

- Updated core package to the latest supported versions.
- Improved logic for handling multiple QaseID values in test results.
- Removed `useV2` configuration option. The reporter now always uses API v2 for sending results.

# qase-behave 1.0.3

## What's new

- Logging of host system details to improve debugging and traceability.  
- Output of installed packages in logs for better environment visibility.  

# qase-behave 1.0.2

## What's new

Added support for specifying multiple test case IDs for a single automated test, improving test case association and
traceability.

```gherkin
@qase.id:2,3,4
Scenario: Test with QaseID
```
# qase-behave 1.0.1

## What's new

Resolved an issue where tests marked with the `qase.ignore` tag were still being submitted to Qase.

# qase-behave 1.0.0

## What's new

The first release in the 1.0.x series of the Behave reporter.
