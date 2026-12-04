# Blender-Linux-build — Character Foundry A/B worker

This repository provides two independent GitHub Actions workflows and bounded, ephemeral runners. It does not use a persistent machine.

## Architecture
- **A (worker-a.yml)** is started independently from GitHub Actions. It downloads official Blender 4.5 LTS once per A session, verifies background execution, then polls the GitHub Issues queue until its idle timeout or maximum session duration.
- **B (worker-b.yml)** is a separate client workflow. It creates a queue request, waits for A to post that request's result, and publishes a job-specific artifact. **B never dispatches, starts, stops, or waits for the end of A's workflow session.**
- A and B have independent workflow runs and runners. Their only coordination channel is the queue issue and its `CF_RESULT` comment.
- Queue labels: `cf-queued`, `cf-running`, `cf-completed`, `cf-failed`.
- A can process multiple queued requests during one session. GitHub destroys its runner when A exits.

## Operating sequence
1. Start **A - Blender Worker** from Actions and choose its session duration and idle timeout.
2. Independently start **B - Character Foundry Job Client** with the requested operation.
3. B posts the request and waits. A claims it, processes it, and posts a `CF_RESULT` comment.
4. B receives that result and publishes its own artifact; A remains available for more queued requests.

If A is not running, B leaves the request queued and waits for an independently started A session. B does not start A.

## Initial operations
- `blender_info`: starts Blender in background mode and reports its version.
- `inspect_glb`: downloads an HTTPS GLB URL (maximum 100 MiB) and imports it read-only. Reports mesh counts, triangles, UVs, materials, armatures, actions, boundary edges, non-manifold edges and degenerate faces.

Inspection is diagnostic only. It does not modify the source or certify animation readiness or engine compatibility.

## Result handoff
A posts a compact JSON result comment as soon as each task finishes. B reads that response and uploads `result.json` plus `summary.json` as its own artifact. B does not wait for A's session to end. A continues polling the queue and uploads its session logs and aggregate results only when it eventually shuts down.

## Security and current handoff limits
- Uses repository-scoped `GITHUB_TOKEN`; no PAT required.
- Actions and Issues must be enabled.
- This repository is public. Do not put confidential model files or secret-bearing URLs in public issue bodies.
- Private storage/authenticated input transfer is required before sending commercial source assets.
- Blender is fetched from the official HTTPS release directory.
- Only HTTPS inputs are accepted; download limit is 100 MiB.
- The initial handoff channel is JSON comments, suitable for reports and metadata. Binary model exports need a separate artifact relay before those operations are enabled.
