# qase-python-commons@5.1.12

## What's new

- `QaseCoreReporter.undelivered_results()` and `QaseCoreReporter.add_undelivered_results()` let a parallel runner pass the number of results its workers failed to send to the process that completes the run. That run is then left open, as it is when a single process fails to send results, and in `testops_multi` mode only the affected project's run is left open. The fallback reporter is not run for these results, because the workers hold them, and a warning says so.

# qase-python-commons@5.1.11

## What's new

- The local report (`report` mode) is built by a process that did not start the run. With parallel runners such as pabot, the last process to finish builds `run.json`, but only the first process had a start time, so building the report failed with `float() argument must be a string or a real number, not 'NoneType'`. The run start time now falls back to the earliest result.

# qase-python-commons@5.1.10

## What's new

- Creating, checking and completing a run, and loading the project, environment, test plan and run links, are now retried on transient errors with the `testops.api.retries` and `testops.api.retryBackoff` settings. Before, only result and attachment uploads were retried, so one 429 or 5xx on run creation lost the whole session's results, and one on completion left the run open. Run creation is retried only on 429 and 503, because after a timeout or another 5xx the run may already exist. A retried completion checks the run status again, so a completed run is not completed twice.
- Test plan selection (`testops.plan.id`) works on the EU cluster and on enterprise hosts. The plan was requested from `api.<host>` instead of `api-<host>`, which the API clients use, so the plan was not found and all tests ran. The request now also uses `testops.api.timeout` and reports errors through the reporter log.
- In `testops_multi` mode, `run.tags` and `run.externalLink` set for a project are applied to that project's run. Before, every run got the global `testops.run` values. A project without its own values still gets the global ones.
- `logging.console` and `logging.file` passed as strings are parsed as booleans, so `--qase-logging-console=false` and `-D qase-logging-console=false` turn console output off. Before, any non-empty string turned it on.
- An unknown `mode` or `fallback` value now logs a warning that lists the valid values. Before, it was ignored silently and the reporter stayed off. `fallback: testops` and `fallback: testops_multi` log a warning too: only `report` works as a fallback.
- Spaces around `QASE_PROFILERS` items are ignored, so `QASE_PROFILERS="network, db"` enables the database profiler.
- `thread` in results now names the thread that ran the test. It used to be computed once, when the module was imported, so every result had the same value.
- `QASE_TESTOPS_MULTI_DEFAULT_PROJECT` is read, as the configuration reference documents.
- `report.connection.local.path` and `report.connection.local.format`, the layout shown in the reporter READMEs, are read as well. `report.connection.path` and `report.connection.format` take precedence when both are set.
- New `ConfigManager.apply_variables()` applies `QASE_*` values from a framework's own variables. They take precedence over the config file, and environment variables take precedence over them.

# qase-python-commons@5.1.9

## What's new

- An invalid `statusMapping` rule no longer stops the reporter from starting. A rule with an unknown status (for example `Invalid=failed`, or a target such as `untested`) raised an error during initialization, which aborted the pytest session with `INTERNALERROR`. Invalid rules are now skipped with a warning and the valid ones are applied, as the status mapping documentation describes.
- Non-string field and parameter values no longer make Qase reject the whole batch of results. The API accepts strings only, so a value such as `qase.fields(("layer", 3))` or a numeric Robot Framework variable in `qase.params` caused every result in its batch to be lost. Such values are now converted to strings before sending.

# qase-python-commons@5.1.8

## What's new

- A step with status `invalid` no longer makes Qase reject the whole batch of results. The API has no `invalid` status for steps, so a single such step caused every result in its batch to be lost; it is now sent as `failed`. The result itself keeps its `invalid` status.

# qase-python-commons@5.1.7

## What's new

- Fixed the `report` fallback losing results. When the TestOps reporter failed mid-run, the results it held were handed to the local report but never written to disk, so the fallback report contained no results. They are now written like any report-mode result.
- A failure to create or check the test run at start no longer disables reporting when `fallback` is set to `report`: the reporter switches to the local report instead.
- Results from batches that could not be delivered after all retries are now written to the fallback report at the end of the run, together with the results that were delivered. Without a fallback the behaviour is unchanged: the loss is logged and the run is left open.
- Fixed the local report failing to compile `run.json` when a result has no relations.
- An invalid setting no longer discards the rest of the configuration. Environment variables and `qase.config.json` used to be applied inside a single error handler, so the first value that failed to parse silently dropped every setting after it — for example, `QASE_TESTOPS_RUN_ID=""` left the reporter with `mode: off` and no project. Each setting is now applied on its own, and an invalid one is logged with its name and skipped.
- Empty `QASE_*` environment variables are treated as not set. This is what CI templates such as `QASE_TESTOPS_RUN_ID=${RUN_ID}` produce when the variable is undefined.
- `testops.batch.size` given as a string (`"50"`) is accepted, and values below 1 are rejected instead of silently sending one result per request.

# qase-python-commons@5.1.6

## What's new

- Fixed run links for the EU cluster. With `testops.api.host` set to `eu.qase.io`, API calls already went to `https://api-eu.qase.io`, but the "Test run link" and "See why this test failed" links pointed to `https://eu.qase.io` instead of the EU web app at `https://app-eu.qase.io`. Web app URLs are now resolved in one place from an explicit table of known clusters; `qase.io` and enterprise hosts (`example.qase.io` → `https://example.qase.io`) are unchanged.

# qase-python-commons@5.1.5

## What's new

- Fixed a hang where an attachment upload could block a reporter thread forever ([#513](https://github.com/qase-tms/qase-python/issues/513)). The configured `testops.api.timeout` was applied to result uploads but never to the API v1 client, so an attachment request that stalled without failing was waited on indefinitely: the batch it belonged to was never submitted, the reporter thread never finished, and `pytest` — one `pytest-xdist` worker in particular — could only be killed by the CI timeout. Every API v1 call now carries the configured timeout.
- Attachment batches are now retried on transient failures using `testops.api.retries` and `testops.api.retryBackoff`, the same policy as result uploads. Previously an attachment error was swallowed inside the upload loop, so the outer retry never saw it. After the attempts are exhausted the reporter logs the failure, drops those attachments and still submits the results — an attachment can no longer cost you the test results.

# qase-python-commons@5.1.4

## What's new

- Fixed silent loss of test results when a batch upload fails ([#504](https://github.com/qase-tms/qase-python/issues/504)). The reporter discarded its only copy of a batch when it started the upload thread rather than when the server confirmed it, so a connection reset made those results cease to exist while the run was still marked complete and the process exited 0. Failed batches are now retried; if a batch still cannot be delivered, the reporter logs an error naming how many results were lost and leaves the run open instead of completing it. In `testops_multi` mode this is tracked per project, so one project's failure does not stop the others completing.
- `ResultCreate.id` is now sent on bulk upload. The v2 API uses it as an idempotency key, and the value was already generated on every result but dropped when building the payload. Without it a retried batch would create duplicate results.
- Added `testops.api.timeout` (default `30`), `testops.api.retries` (default `3`) and `testops.api.retryBackoff` (default `2`), with `QASE_TESTOPS_API_TIMEOUT`, `QASE_TESTOPS_API_RETRIES` and `QASE_TESTOPS_API_RETRY_BACKOFF` overrides. Retries cover transport failures and HTTP 408/429/5xx, honour `Retry-After`, and never fire on 400/401/403/404/413/422/507. `retries` counts total attempts, so `0` sends once without retrying.
- Set an explicit request timeout on result uploads. There was none, so a connection that stalled rather than failed hung the session at teardown until CI killed the job.
- Pinned urllib3's own retry policy off (`Configuration.retries = 0`). It was left unset, so urllib3's defaults applied and would have multiplied with the new application-level retry.

# qase-python-commons@5.1.3

## What's new

- Lowered the maximum batch size from 2000 to 200 results per request, matching the new bulk-results API cap. `BatchConfig.set_size` now rejects a size above 200, and both TestOps reporters clamp the configured size with `min(200, ...)`. The default stays 200, so setups on defaults are unaffected.

# qase-python-commons@5.1.2

## What's new

- Added `QaseTestOpsMulti.set_run_ids()` to seed run ids for several projects in one call, and routed `QaseCoreReporter.set_run_id()` to use it when invoked with a dict. Required for xdist workers in `testops_multi` mode, where the controller produces a `{project_code: run_id}` mapping that workers must replay locally.
- Masked the API token in the debug config dump. `QaseCoreReporter` now logs the config through `sanitize_config_for_log`, which keeps the first three and last four characters of `testops.api.token` and replaces the middle with `****`. Tokens of 7 chars or fewer are fully replaced. Mirrors the `token-masker` contract used in `qase-javascript-commons`.

# qase-python-commons@5.1.1

## What's new

- Fixed tags not appearing in local report mode. Tags are now synced to `fields["tags"]` immediately when `add_tags()` is called, instead of only during API result preparation.

# qase-python-commons@5.1.0

## What's new

- Added support for test-level tags. You can now assign tags to individual test results using the `@qase.tags()` decorator (pytest), `@qase.tags:` tag (behave, Robot Framework), or `QaseTags.` prefix (Tavern). Tags are sent to the API as a comma-separated string in the `tags` field of the result.
- Added `tags: List[str]` property to the `Result` model with `add_tag()`, `add_tags()`, and `get_tags()` methods.

# qase-python-commons@5.0.7

## What's new

Unified HostData model to align field names across all Qase reporter languages:

- Renamed `python` -> `language` and `pip` -> `packageManager` in host data dictionary.
- Normalized `system` field to lowercase (`windows`, `darwin`, `linux`).
- Removed legacy `QaseUtils.get_host_data()` in favor of `get_host_info()` from `host_data.py`.
- X-Platform headers retain language-specific keys (`python=`, `pip=`).

# qase-python-commons@5.0.6

## What's new

- Fixed `ModuleNotFoundError: No module named 'pip'` in environments managed by `uv`, which does not install `pip` by default. The `pip` import is now optional with a fallback to `"unknown"` for telemetry version reporting. Resolves [#466](https://github.com/qase-tms/qase-python/issues/466).

# qase-python-commons@5.0.3

## What's new

- Added support for excluding hosts from the network profiler. You can now specify a list of hosts to exclude using the `excludeHosts` option in the profilers config or the `QASE_PROFILER_NETWORK_EXCLUDE_HOSTS` environment variable. The Qase API host is always excluded automatically. Resolves [#455](https://github.com/qase-tms/qase-python/issues/455).
- Fixed a bug where the `requests` library wrapper in the network profiler did not filter excluded domains (only the `urllib3` wrapper did).

# qase-python-commons@5.0.2

## What's new

- Aligned report mode with specification schema:
  - Renamed output file from `report.json` to `run.json`
  - Replaced `broken` status with `blocked` in run statistics
  - Added automatic conversion of all step data types to TEXT format for report serialization

# qase-python-commons@5.0.1

## What's new

- Fixed an issue where the test run link was not being generated correctly when filtering by status.

# qase-python-commons@5.0.0

## What's new

- Added support for multi-project reporting. You can now send test results to multiple Qase projects simultaneously.

# qase-python-commons@4.1.10

## What's new

- Updated the `qase-api-client` dependency to the latest version.
- Updated the `qase-api-v2-client` dependency to the latest version.

# qase-python-commons@4.1.6

Improved the upload mechanism for attachments. Now the reporter will upload attachments in batches of 20 files.

# qase-python-commons@4.1.5

## What's new

- Fixed an issue where the test run ID and plan ID were not being set correctly from Environment Variables.
- Fixed an issue where the batch size was not being set correctly from Environment Variables.

# qase-python-commons@4.1.3

## What's new

- Added support for database profilers. You can now profile your database operations with Qase. More information about database profilers can be found in the [docs](docs/DATABASE_PROFILERS.md).

# qase-python-commons@4.1.2

## What's new

- Fixed compatibility with time mocking libraries like `freezegun`. When tests use `freezegun` to mock time, Qase reporters now correctly report real timestamps instead of mocked ones. This prevents "Data is invalid" errors from Qase API when execution timestamps are in the past. Resolves [#415](https://github.com/qase-tms/qase-python/issues/415).

# qase-python-commons@4.1.1

## What's new

- Added support for automatic public report link generation.

# qase-python-commons@4.1.0

## What's new

- Added support for logging configuration. More information about logging configuration can be found in the [docs](docs/LOGGING.md).

# qase-python-commons@4.0.1

## What's new

- Added support for status mapping. More information about status mapping can be found in the [docs](docs/STATUS_MAPPING.md).

# qase-python-commons@4.0.0

## What's new

- Unsupport Python 3.7 and 3.8. Support Python 3.9, 3.10, 3.11, 3.12, 3.13.
- Updated the `qase-api-client` dependency to the latest version.
- Updated the `qase-api-v2-client` dependency to the latest version.

# qase-python-commons@3.5.8

## What's new

- Updated the `qase-api-client` dependency to the latest version.

# qase-python-commons@3.5.7

## What's new

- Fixed an issue where step request data was not being set correctly.

# qase-python-commons@3.5.6

## What's new

- Added support for updating external link for a test run.

# qase-python-commons@3.5.5

## What's new

- Improved test failure status handling across all reporters
- Added support for `invalid` status to distinguish non-assertion errors from assertion failures
- Updated `Execution` and `StepExecution` models to support `invalid` status
- Updated `RunStats` to track `invalid` status count
- Enhanced status filtering documentation to include `invalid` status
- Assertion errors (AssertionError) now map to `failed` status
- Non-assertion errors (setup failures, exceptions, etc.) now map to `invalid` status

## Migration Guide

The new `invalid` status provides better distinction between:
- `failed`: Test failed due to assertion error (test logic issue)
- `invalid`: Test failed due to non-assertion error (infrastructure/setup issue)

This change affects all reporters (pytest, tavern, behave, robotframework) and provides more accurate test result reporting.

# qase-python-commons@3.5.4

## What's new

- Added support for filtering test results by status.

# qase-python-commons@3.5.3

## What's new

- Added support for test run configurations. You can now specify configurations when creating test runs.
- Configurations can be specified in `qase.config.json`, environment variables, or CLI parameters.
- Support for automatic creation of configurations if they don't exist (controlled by `createIfNotExists` option).
- Added new models: `ConfigurationValue` and `ConfigurationsConfig` for handling test run configurations.
- Added methods in `ApiV1Client` for getting, finding, and creating configurations via API.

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

# qase-python-commons@3.5.2

## What's new

- Fixed an issue where the test run wasn't being completed before the results were uploaded.

# qase-python-commons@3.5.1

## What's new

- Fixed an issue where the test run was being completed before the results were uploaded.

# qase-python-commons@3.5.0

## What's new

- Added support for test run tags.
- Added support for excluding parameters from test results.
- Added support for signature generation. Now, the signature is generated based on the testops ids, suites and parameters.

# qase-python-commons@3.4.4

## What's new

Fixed an issue with the usage of the `pytest.skip` method iside a step body.

# qase-python-commons@3.4.3

## What's new

Improved logging and fixed several issues.

# qase-python-commons@3.4.2

## What's new

Fixed an issue with parsing boolean values from file-based configuration.

# qase-python-commons@3.4.1

## What's new

Fixed an issue with enum serialization in models

# qase-python-commons@3.4.0

## What's new

- Updated API clients to the latest supported versions.
- Improved logic for handling multiple QaseID values in test results.
- Removed `useV2` configuration option. The reporter now always uses API v2 for sending results.

# qase-python-commons@3.3.2

## What's new

- Logging of host system details to improve debugging and traceability.  
- Output of installed packages in logs for better environment visibility.

# qase-python-commons@3.3.1

## What's new

- Implemented local time support for test run creation to improve time tracking.
- Enhanced handling of start and end times for tests and steps, ensuring greater accuracy in reporting.

# qase-python-commons@3.3.0

## What's new

Enabled support for assigning multiple IDs to a single test result, allowing better traceability across test cases.

# qase-python-commons@3.2.7

## What's new

Resolved an issue where the defect field in the configuration was ignored during test result submission.

# qase-python-commons@3.2.5

## What's new

Updated logger to write logs to a single file from multiple threads, ensuring better concurrency handling and
readability.

# qase-python-commons@3.2.4

## What's new

- Support for custom statuses of xfail-marked tests in pytest.
- Default statuses: `skipped` (failed xfail) and `passed` (successful xfail).
- Configuration values can be set via `qase.config.json` or environment variables:
  - `QASE_PYTEST_XFAIL_STATUS_XFAIL`
  - `QASE_PYTEST_XFAIL_STATUS_XPASS`

# qase-python-commons@3.2.3

## What's new

Updated the handling of Gherkin steps to concatenate `keyword` and `name` into the action field when they differ,
providing
a more descriptive step action.

# qase-python-commons@3.2.2

## What's new

Fixed an issue with the `upload_attachment` method:

```log
attached.extend(self._upload_attachment(project_code, attachment))
TypeError: 'NoneType' object is not iterable
```

# qase-python-commons@3.2.1

## What's new

Use the API v2 client by default. If you want to use the API v1 client, specify the `useV2` option in the config file or
the environment variable `QASE_TESTOPS_USEV2` as `False`.

# qase-python-commons@3.2.0

## What's new

Updated the `file` reporter and support new API v2 client

# qase-python-commons@3.1.9

## What's new

Added configuration for Playwright framework. You can specify the `video`, `trace` and `output` options.

# qase-python-commons@3.1.7

## What's new

Fixed an issue with the `upload_attachment` method:

```log
"attachments": [attach.hash for attach in attached],
AttributeError: 'list' object has no attribute 'hash'
```

# qase-python-commons@3.1.7

## What's new

Show a test run link in end of log.

# qase-python-commons@3.1.6

## What's new

Change logic for uploading attachments. Now, the `upload_attachment` method won't return an error if the file is not
found.

# qase-python-commons@3.1.5

## What's new

Support `author` field in the test case model.
You can specify author name or email in fields.

# qase-python-commons@3.1.4

## What's new

- Add `clear` method to set the runtime to the base state.
- Make the `network` profiler thread safe.

# qase-python-commons@3.1.3

## What's new

Fix an issue with logging. The logger didn't write logs to the file if the OS used special encoding.

# qase-python-commons@3.1.2

## What's new

Support `suite` field in the test case model.

# qase-python-commons@3.1.0

## What's new

Minor release that includes all changes from beta versions 3.1.0b*.
Also added support for group parameters.

# qase-python-commons@3.1.0b7

## What's new

Fixed the following issue:

```log
HTTPSConnectionPool(host='api.qase.io', port=443): Max retries exceeded with url: /v1/plan/DEMO/1 (Caused by SSLError(SSLCertVerificationError(1, '[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: self-signed certificate in certificate chain (_ssl.c:1000)')))
```

# qase-python-commons@3.1.0b6

## What's new

Reporters didn't send information about fields, like `title`, `description`, etc, to the Qase.
Now, the reporters will send all the information about the test case to the Qase.

# qase-python-commons@3.1.0b4

## What's new

Show a link to the test result in the Qase when the test has failed.

# qase-python-commons@3.1.0b3

## What's new

Fixed the problem [#176] with bool parameters. The config manager didn't get values in uppercase.

# qase-python-commons@3.1.0b2

## What's new

Fixed the following issues:

```log
AttributeError: 'QaseConfig' object has no attribute 'validate_config'
```

```log
'Run' object has no attribute 'to_json'
```

# qase-python-commons@3.1.0b1

## What's new

1. Change config type from `dict` to `object`
    - Add new config models.
    - Update retrieving data from the config in all dependencies.

2. Add a new configuration option `rootSuite` to specify a root suite.
   This option is available in the config file and the `QASE_ROOT_SUITE` env variable.

# qase-python-commons@3.0.3

## What's new

Fix an issue with getting bool parameters from the config when the parameter's value is `False`

# qase-python-commons@3.0.2

## What's new

First release in the 3.0.x series of the commons package.

# qase-python-commons@3.0.2b9

## What's new

Fixed an issue causing "Errno 22" error on Windows:

```log
[Errno 22] Invalid argument: .\\logs\\_20240101_00:00:00
```

# qase-python-commons@3.0.2b8

## What's new

Fixed the following issues:

- Return a correct default value from the config if the value was not found.
- Mark the `Field` model as exported.
- Fix the problem where the test run is completed before the results are sent.

# qase-python-commons@3.0.2b7

## What's new

Fixed the following issue:

```log
Creating instance failed: OSError: [ Errno 22 ] Invalid argument: './logs\file.log'
```

# qase-python-commons@3.0.2b6

## What's new

Fixed the following issue:

```log
[ ERROR ] Taking listener 'qaseio.robotframework.Listener' into use failed: 
    Importing listener 'qaseio.robotframework.Listener' failed: 
       ModuleNotFoundError: No module named 'pkg_resources'
```

# qase-python-commons@3.0.2b5

## What's new

A number of improvements in the network profiler:

- Ignoring requests to `qase.io` host.
- Checking that attributes `body` and `headers` are in the request.
- Fixed ignoring response for the `urllib3` package.
- Added a creation step for redirected requests

# qase-python-commons@3.0.2b4

## What's new

The sleep profiler was turned off until the test data collection was completed.
Now the profilers will turn off after the test is completed.

# qase-python-commons@3.0.2b3

## What's new

Added support for API V2. Specify the `useV2` option in the config file or the environment variable `QASE_TESTOPS_USEV2`

# qase-python-commons@3.0.2b2

## What's new

Migrate from old `qaseio` client to new `qase-api-clinet` client.  
