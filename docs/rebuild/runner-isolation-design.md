# Project Runner Isolation Decision

Status: proposed implementation decision for review
Date: 2026-12-12
Applies to: agent-authored Remotion/React/TypeScript/GSAP/SVG projects submitted to OpenMontage

## Decision

Use one short-lived Modal Sandbox per render attempt as the execution boundary for submitted project code. Keep the OpenMontage API and durable job manager outside the sandbox. The existing worker becomes a trusted orchestration process: it validates the package contract, creates/monitors the sandbox through a runner adapter, retrieves outputs, and updates PostgreSQL. It must never execute submitted JavaScript/TypeScript locally.

Modal Sandboxes are specifically documented for executing untrusted arbitrary code. The current Modal Python SDK release notes (1.7.0, 2026-12-01) add fine-grained outbound policies and secret injection, but the first render profile does not need outbound access; use a network-disabled sandbox rather than adding an allowlist prematurely.

## Trust boundaries

### Trusted control plane
- FastAPI: authentication, upload limits, durable job creation/status/cancellation and signed artifact access.
- PostgreSQL: source of truth for job state, idempotency, attempts, events and recovery.
- Existing worker/orchestrator: claims jobs, validates package metadata, starts and supervises remote execution, retrieves artifacts, runs independent FFprobe checks, and records results.
- Modal controller credentials: available only to the trusted worker/controller environment. Never pass them to a sandbox.
- Local/object artifact storage: receives files only after the sandbox has completed and outputs have been copied back.

### Untrusted render plane
- One disposable Modal Sandbox per render attempt.
- Receives only the validated project archive and non-secret render parameters.
- Runs a server-pinned runtime image containing Node, Remotion CLI/runtime, Chromium headless shell, FFmpeg/FFprobe and the exact approved dependency set.
- Has no database credentials, API keys, signing secrets, webhook credentials, host mounts, shared persistent volumes, Docker socket, or access to the worker filesystem.
- Network access is disabled for the initial profile. Projects must bundle all assets; runtime network fetches are unsupported.
- Has explicit CPU, memory, wall-clock and storage limits. Sandbox lifetime is bounded and the sandbox is terminated on success, failure, cancellation or timeout.

## Render attempt flow

1. API authenticates the request and stores the archive as an immutable job input. It does not extract or execute it.
2. Worker claims the durable job and runs the existing package validator. Validation is a metadata/contract gate, not proof that source code is safe.
3. Worker asks the Modal runner adapter to create a disposable sandbox using a pinned runtime image and server-controlled resource limits.
4. The adapter transfers the archive into the sandbox. The sandbox rechecks ZIP integrity/CRC, rejects unsafe paths and extracts into a fresh per-attempt workspace. Extraction must not follow symlinks or overwrite runtime-owned files.
5. The sandbox runs the fixed server-owned Remotion command against the manifest-selected entry point/composition. It does not run package scripts, install dependencies, or accept a package-supplied package.json, Dockerfile, shell script or runtime profile.
6. The sandbox writes a fixed output set: MP4, thumbnail, render manifest, optional caption sidecar, and render diagnostics. It must not choose arbitrary output paths.
7. The adapter copies the fixed output set back to the trusted worker. The worker terminates the sandbox in a finally/cleanup path.
8. Trusted OpenMontage code runs FFprobe and independent artifact-integrity checks, stores outputs, and updates job state/callbacks.
9. n8n receives the result and owns creative review/revision decisions. OpenMontage does not add an LLM or creative QA agent.

## Runtime image and dependency policy

- Build the runtime image from a pinned base and lock the Node, Remotion, React, Chromium and supporting package versions.
- Runtime dependencies are installed at image-build time, not per job.
- The submitted archive cannot supply or override package manifests, lockfiles, install hooks, Docker configuration or runtime profile.
- Project source may use only the approved runtime surface. Because JavaScript can access Node built-ins, sandbox isolation remains mandatory even with an allowlisted dependency set.
- Runtime image updates are versioned. A job records the exact runtime image/profile version so retries are reproducible.
- No arbitrary network access for fonts, images, npm packages, APIs or remote media. n8n must package all required assets before submission.

## Resource and lifecycle policy

Initial values should be conservative defaults, then tuned against the benchmark:
- CPU: 2 cores.
- Memory: 4 GiB hard limit.
- Sandbox wall-clock timeout: 15 minutes per attempt.
- Output cap: 500 MiB total.
- Maximum render duration and dimensions remain governed by the manifest validator and server policy.
- One sandbox per attempt; no long-lived shared sandbox between customers/jobs.
- Cancellation requests terminate the active sandbox and then transition the durable job to cancelled.
- Timeouts and sandbox infrastructure failures are retryable only within the existing bounded retry policy. Invalid source/package errors are permanent.
- Do not automatically retry deterministic render failures without recording the attempt and error.

These are starting limits, not guarantees of render performance. The 1080x1920, 30fps Loop Lore benchmark will determine whether the limits are appropriate.

## Runner adapter boundary

The orchestration layer should depend on a small interface, not Modal SDK objects:

- `submit(job_id, archive_path, runtime_profile, limits) -> attempt_handle`
- `wait(attempt_handle, timeout, cancellation_check) -> RunnerResult`
- `cancel(attempt_handle) -> None`
- `collect(attempt_handle, destination) -> RunnerArtifacts`

The first implementation should include:
1. A fake runner for deterministic unit/integration tests.
2. A Modal runner adapter behind an optional dependency/configuration boundary.
3. No local-subprocess runner for untrusted submitted code, including in development. Local development can use the fake runner or a developer-controlled isolated sandbox that follows the same contract.

The API and database should not know Modal-specific identifiers. Store provider/attempt metadata as opaque operational metadata, without exposing credentials or coupling the public API schema to Modal.

## Failure and security cases to test

- Malformed ZIP, CRC failure, duplicate paths, traversal, symlink entries and file/directory collisions.
- Oversized archive, decompression bomb, excessive file count, unsupported file types and missing referenced assets.
- Source attempting to read environment variables, traverse the filesystem, spawn child processes, open sockets, access metadata endpoints, or write outside its workspace.
- Sandbox creation failure, startup timeout, render timeout, worker restart, cancellation during render, lost controller connection and artifact-copy failure.
- Missing, malformed, oversized or unexpected output artifacts.
- Sandbox cleanup after every terminal path.
- Duplicate job submission and retry idempotency.
- Ensure no Modal secret or OpenMontage credential is present inside the sandbox environment.

## Trade-offs

Modal adds a hosted execution dependency and per-render compute cost, but avoids granting arbitrary project code access to the existing worker container, its database credentials, or shared job volume. A custom self-hosted sandbox service would add substantially more operational and security work for a solo builder. Revisit only if measured cost or provider constraints justify it.

## Implementation sequence

1. Keep the current VideoSpec worker path unchanged.
2. Finish package validator CI and harden archive edge cases.
3. Define runner protocol, typed result/errors, and fake runner tests.
4. Build and verify the pinned Modal runtime image with a trivial trusted fixture.
5. Implement Modal adapter and cancellation/cleanup tests.
6. Integrate project jobs behind a distinct job kind; do not route legacy VideoSpec jobs through the new runner.
7. Add project upload/result endpoints and immutable input/output storage.
8. Run the Loop Lore benchmark and inspect the actual video/contact sheet before retiring any legacy path.
