# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## Unreleased

## 0.5.1 - 2026-09-05

### Changed

- Updated locked runtime and development dependencies, including niquests 3.21.1, orjson 3.12.0, Ruff 0.16.6, and ty 0.0.78, and moved to the uv-build 0.12 series.
- Verified native and mocked async response context managers with niquests 3.21.1 while retaining compatibility with niquests 3.17.0 outside its upstream context-manager limitation.

### Fixed

- Preserved Session response hooks, redirects, and cookie handling by intercepting selected transport adapters, including custom mounted adapters.
- Returned async streaming responses with working content, text, JSON, iteration, and close operations.
- Recorded pass-through responses, transport failures, and cancelled asynchronous calls on the corresponding `Call`, including concurrent requests.
- Preserved response cookie metadata without duplicating cookies during Session extraction.
- Returned empty response bodies as bytes and honored response Content-Type encodings.
- Normalized literal URLs with niquests preparation, including Unicode, spaces, IDNA hostnames, host casing, and empty paths.
- Matched `host` against the hostname rather than including ports, credentials, or IPv6 brackets.
- Preserved semicolon path segments when matching `path`, avoiding both missed and unintended matches.
- Skipped unused-route assertions after failed, skipped, or xfailed pytest setup and test phases, while still cleaning up the router.

## 0.5.0 - 2026-07-26

### Added

- Added the public `niquests_mock.ANY` matcher for individual query parameter values, including compatibility with `unittest.mock.ANY` and custom equality matchers.

### Changed

- Preserved matcher objects during query parameter normalization while retaining scalar, ordered duplicate-value, and parameter-presence semantics.
- Updated the development toolchain and tightened Ruff, ty, and pre-commit validation.
- Standardized internal package imports on absolute `niquests_mock.*` paths.

### Fixed

- Prevented `bytes` and `bytearray` query matcher values from being expanded into integer sequences.

## 0.4.0 - 2026-06-13

### Added

- Documented strict mode, pass-through, matching precedence, side effects, async usage, concurrency semantics, release workflow, and RESPX compatibility notes.
- Added regression coverage for router lifecycle, pass-through, diagnostics redaction, marker validation, async side effects, async task context behavior, thread behavior, query/header matching edge cases, and `niquests` runtime compatibility.
- Added PyPI smoke workflow and release-time smoke verification for published packages.
- Added a `CONTRIBUTING.md` release playbook with recovery steps for failed publishes and GitHub Releases.
- Included examples in test/typecheck validation.

### Changed

- Hardened router patch lifecycle with explicit patch-depth/state guards.
- Moved response construction helpers into a dedicated internal module while preserving the public `build_response` export.
- Extracted diagnostic summary helpers into a dedicated internal module.
- Tightened async side-effect typing.

### Fixed

- Redacted sensitive header, query param, body, and JSON matcher details from assertion and route diagnostics.
- Unknown `niquests_mock` pytest marker keyword arguments now fail early with `pytest.UsageError`.
