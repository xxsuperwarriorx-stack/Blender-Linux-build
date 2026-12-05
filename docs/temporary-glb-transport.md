# Temporary GLB input transport and cleanup

## Scope

This document records the supported handoff contract for Character Foundry jobs that process a GLB. The queue issue carries instructions and a temporary HTTPS download URL; it must not carry the binary model itself.

## Current transport contract

1. The producer places the source GLB in a temporary HTTPS object store and obtains a direct-download URL.
2. The producer creates a `[CFQ]` issue whose JSON body contains `operation`, `job_id`, `input_url`, and operation parameters. Never put credentials or signed URL query strings in comments or logs.
3. B discovers an A run whose workflow path is `.github/workflows/worker-a.yml` and whose status is `in_progress`. B writes that exact run ID into `target_worker_run_id`. It must not bind to a queued, completed, or historical A run.
4. A downloads the HTTPS input to its job-scoped temporary folder. The worker enforces HTTPS and a 100 MiB maximum. The current Shadow Star Girl GLB is about 3.1 MB.
5. A runs the requested Blender operation and writes the candidate, report, renders, and result metadata to `worker-output/results/<issue-number>/`.
6. A closes the issue with the result comment. B waits for a result from the exact A run, downloads A's session artifact, packages its own result artifact, then posts `CF_B_DONE`.
7. A's cleanup job waits up to four minutes for B's acknowledgement and deletes the processed issue. The temporary source object must be deleted by the uploader after A has downloaded it (or by a short object-store TTL if the producer crashes).

## Retention policy — do not change

The existing workflow currently specifies:
- A session artifact: `retention-days: 3`
- B task artifact: `retention-days: 7`

These values are existing policy and are intentionally unchanged. Do not add or modify `retention-days` when implementing temporary input transport. Input-object lifetime is separate from GitHub Actions artifact retention.

## Important implementation boundary

The GitHub connector currently available for this project can create/edit text files, issues, comments, and inspect/download workflow artifacts. It does **not** expose a binary upload operation for a 3.1 MB GLB or an object-storage upload operation. Consequently, the HTTPS consumer in `scripts/worker.py` is ready, but a producer-side upload adapter cannot be completed solely with the currently exposed connector actions.

To finish the producer without exposing the model in the repository, configure one of these upload adapters outside the repository:
- a private object-storage bucket with a short-lived signed GET URL; or
- a private temporary upload service that returns a short-lived HTTPS download URL.

The adapter must return a direct HTTPS URL readable by the GitHub Actions runner without interactive login. Do not commit the GLB, put it in a public repository, or put long-lived credentials in the issue body. Prefer a signed URL with read-only scope and a short expiry sufficient for A to download the file.

## Verification checklist

- [ ] Upload a test GLB to temporary storage and obtain a direct HTTPS URL.
- [ ] Confirm the URL is downloadable from a GitHub-hosted runner.
- [ ] Queue a `rig_step` request for the head bone, targeting the currently active A run.
- [ ] Confirm A downloaded the exact input and produced `candidate.glb`, `rig_step.json`, `blender.log`, and 42 view renders.
- [ ] Confirm B retrieved A's result artifact and published its own task artifact.
- [ ] Confirm B posted `CF_B_DONE` before A's cleanup deletes the issue.
- [ ] Confirm the temporary source object is deleted or expires independently.
- [ ] Confirm A artifact retention remains 3 days and B artifact retention remains 7 days.

## Current status

The consumer-side HTTPS download and worker queue are implemented. The issue cleanup handshake is implemented. The remaining dependency is the producer-side binary upload adapter and its storage credentials. Until that adapter is configured and a real upload is tested, do not report an end-to-end GLB transfer or rig operation as successful.
