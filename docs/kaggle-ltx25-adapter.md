# P1: private Kaggle batch execution adapter

This adapter connects the persistent local production ledger to the official
Kaggle CLI. It is opt-in, does not acquire credentials, with live authentication, cache inventory and mounted SHA-256 verification.
The first real GPU submission created only a draft; no executable version or active GPU was observed. Tests exercise fake provider transport and real local bundles.
It does not change the benchmarked LTX-2.5 graph, model, seed, or native profile.

## Before a live pilot

- Use a persistent owner-only ledger and asset store configured as in
  [the ledger guide](ltx25-ledger.md). Use one ledger per Kaggle account.
- Install a current official Kaggle CLI supporting version-specific kernel
  status/output, private GPU kernels, accelerator selection and run timeouts.
  Authenticate outside this application. Do not put tokens in commands,
  notebooks, the repository, or the ledger.
- Confirm the account's actual remaining free T4 quota and all other GPU
  sessions stopped. This adapter takes a fresh observed quota JSON; there is
  no verified automatic account quota or billing query yet. Do not authorize
  a paid account/accelerator. The only accelerator requested is NvidiaTeslaT4
  (Kaggle's T4 pool; execution uses GPU 0, same existing 15 GB profile).
- Confirm an existing private owner-controlled Kaggle dataset containing the
  exact approved five cached weight files is attached and accessible at the
  selected mount. The five SHA-256 digests were verified against the exact
  upstream model revision during CPU-only cache preparation and are pinned
  in the restore module. Mounted-cache restore copies each approved file to
  local scratch and verifies its SHA-256 in the same read, without HF_TOKEN,
  Hugging Face metadata requests, or fallback downloads. The local copy requires
  39.69 GB plus the existing disk reserve; no persistent second cache is created.
  Runtime dependency checks and the exact approved render graph remain unchanged.
  Verify the actual dataset mount on CPU before allocating a GPU.
- Confirm that the selected GitHub SHA passed CI and is accessible in Kaggle.
  The provider runtime must match the verified benchmark runtime. A new
  private Kaggle notebook may start on a different base; the worker rejects
  incompatible bases. Select a single opening keyframe only after review.
- Official documentation:
  https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md
  and https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels_metadata.md.

## CPU-only provider readiness

Run the adapter's `preflight --owner OWNER --code-sha REVIEWED_SHA --cache-dataset OWNER/CACHE --cache-mount /kaggle/input/CACHE --authorized` before attempting a GPU allocation. It queries only the dataset file inventory; it does not reserve a ledger attempt or download files. It requires an authenticated official CLI, a cache dataset whose expected five file paths and exact reported byte counts match the pinned model, and a matching mount. The official CLI 2.2.6 response was verified against an existing small private dataset: `name,size,creationDate`, with `size` as a raw integer byte count. The same read-only guard is mandatory before submission. A missing, duplicate, malformed, truncated, or incorrectly sized expected file holds before reservation or GPU allocation. `reported_sizes_verified` means only metadata matched; `bytes_verified` remains false until actual SHA-256 checks in the mounted worker. This is **not** byte-content, privacy, account quota, or secret verification: the operator confirms private dataset ownership and actual free quota. When dataset activation is still in progress or the provider returns an error, hold the attempt; never create a duplicate cache or allocate a GPU to investigate.

For first deployment, connect the CLI via the official Kaggle authentication
mechanism on a persistent trusted execution host. Never paste a token into a
chat, commit, notebook, or log. If a private cache does not exist, first assess
whether the account's free storage can accommodate the pinned 39.7 GB weights;
do not create or upload a large dataset until storage and access are verified.

## Measured cache preflight and conservative cold allowance

The authenticated metadata-only preflight does not require the weight dataset
attached to the CPU controller: pass the future worker mount explicitly. A live
CPU integrity check verified all five pinned SHA-256 hashes (39,689,918,812
bytes) in 310.7 seconds. The 720-second cold setup allowance is conservative,
not a measured GPU runtime. One shot reserves 720 + 387 + 120 = 1,227 seconds
(20m27s), within the hard 1,800-second session cap. The worker checks this
allowance before and after checkout; provider queue time also consumes it.
Do not initiate a GPU job solely to investigate setup failures. No profile,
weight, graph, seed or render quality setting changes.

## Live render stall and local staging

On 30 December 2026 the retry successfully reached Kaggle, restored the pinned
runtime and verified its model files in 274.1 seconds. The 1,625.1-second
run failed when the parent render command exceeded its 1,343-second limit.
The preserved ComfyUI log reported `fast_disk=False` for the dataset-mounted
text encoder, VAEs and transformer and remained at step 0/8 (model initializing).
No MP4 was produced. The provider and CPU controller were confirmed stopped.

The next change stages approved files on local scratch during SHA-256
verification. ComfyUI links resolve to these local files instead of the
dataset mount. This addresses the observed storage bottleneck without changing
the model, graph, seed, runtime flags or output quality. Local validation
covers valid files, tampering and interrupted staging. Real Kaggle throughput
and a successful render still need validation. The two-attempt ledger cap
remains in force; the failed pilot is not authorization for another GPU job.

## Pilot transport failure and recovery

The first live attempt (private worker `adaac0e960bc4d7ea6310bea5e55ef9c`)
returned an ambiguous acknowledgement; Kaggle displayed a draft and zero saved
versions, and CLI status returned 404. No active GPU worker was observed.
The actual approved opening bundle expands to 1,933,820 base64 characters,
already above Kaggle's reported 1 MB committed source limit (see
https://www.kaggle.com/product-feedback/553902). This is a likely explanation,
not a captured provider error from the failed call. The new conservative
750,000-byte source limit rejects oversized inline submissions before ledger
reservation. The existing private input dataset can supply the approved bundle
without reuploading the image or weights or changing the approved render graph.

CPU-only transport check: append `--bundle-dir /path/to/approved/bundle
--bundle-dataset OWNER/INPUTS --bundle-mount /kaggle/input/datasets/OWNER/INPUTS/chapter-1`
to the authorized preflight command. The resulting exact job hash, metadata
size verification, and conservative generated-source bound do not start GPU
or reserve an attempt. The GPU worker independently verifies mounted bytes.
Provider submission errors expose fixed diagnostic categories, never raw
stdout/stderr or credentials. No category authorizes an automatic retry.
The existing ambiguous attempt stays locked until separately reconciled;
do not submit a new attempt or reset the ledger based only on a 404.

## Commands

All commands are local unless explicitly authorized. Example placeholders
must be replaced by actual private account and observed values. Use
`python -m creator_studio.kaggle_ltx25_adapter --root "$CREATOR_LTX25_LEDGER_ROOT"`
as the command prefix.

1. `submit PROJECT_ID bundle --owner OWNER --code-sha REVIEWED_SHA --cache-dataset OWNER/CACHE --cache-mount /kaggle/input/CACHE --quota quota.json --opening-approved --authorized`
   reserves one attempt and stages the exact validated job, graph and anchor
   inline only if total generated source stays below 750,000 bytes. For larger
   approved bundles, attach an existing private input dataset using
   `--bundle-dataset OWNER/INPUTS --bundle-mount /kaggle/input/datasets/OWNER/INPUTS/chapter-1`.
   The worker copies only the three manifest-bound files after exact size and SHA-256
   verification; the source carries no image bytes. A new unique notebook name
   is derived from the attempt, with version 1 only. It sends at most one CLI
   push per ledger attempt. The remote timeout is bounded by observed free
   quota and the existing 30-minute policy. Queue time and local elapsed time
   are charged conservatively from the quota observation (earliest possible
   allocation time); stale/insufficient quota holds rather than renders.
   The batch script uses the existing pinned worker and bounded cache restore,
   never bypassing the worker checks. The script writes an attempt marker after
   render. A terminal batch run should release the GPU, but actual provider
   session termination and quota charging are not verified by the adapter.
2. `poll ATTEMPT_ID --authorized` checks the exact notebook version and records
   the observed state. Call once per monitoring cycle; there is no busy polling,
   automatic resend, or automatic retry. A timeout or unexpected status holds.
   Do not edit or rerun these attempt notebooks externally. If a submission
   acknowledgement is lost, reconcile the version using the durable manifest;
   a missing notebook is not evidence of no submission.
3. `retrieve ATTEMPT_ID --authorized` downloads the three named files for a
   successful attempt, checks the attempt/job/code marker and existing pinned
   worker receipt, and performs real native clip intake. The downloaded copy is
   temporary; the validated asset and private intake receipt remain. Repeated
   retrieval of a valid local receipt does not download again. Use the existing
   ledger review command for visual/action review; a returned file is not
   automatically approved.
4. Confirm stopped GPU and actual free quota before another shot. Investigate
   failed/unknown attempts; do not reuse a notebook/version. If the CLI cannot
   reconcile a bound ambiguous request, operator investigation is required;
   the ledger intentionally holds it rather than allowing a duplicate.

## Limitations

The CPU controller has verified Kaggle API authentication and all five source
weights against the pinned revision. The repaired transport still requires a live input inventory check, actual
remaining Kaggle quota, provider timeout validation and a reviewed GPU pilot; these cannot be inferred from unit tests. The CLI may internally retry or the provider may queue
longer than expected; the local adapter does not claim exactly-once provider
execution. A version-specific status response is required; do not use an
older CLI that silently ignores version selection. Private notebook storage
accumulates one notebook per attempt; clean it up only after the approved
media and receipts are preserved and explicit retention review. No automatic
deletion, dataset creation, YouTube publishing or paid services.
