# Sequential shot quality review

After a provider job succeeds, `ltx25_flow --read-provider` retrieves the exact
version once, verifies its intake, and generates a private quality evidence
packet. It scans all 49 native frames downsampled to 160×96 and produces a
chronological contact sheet, job and source hashes, scene requirements and
quality warnings. Repeated calls reuse the intake and verify existing evidence.

A trusted reviewer (an authorized visual model/agent or an operator) must
inspect the actual video and planned action, then supply a JSON response using
the evidence, job and source hashes returned by the packet. The response has
five named checks, each pass/fail/uncertain, observed start/middle/end frame
indices, reviewed_motion=true, and a concise specific evidence string.
Pass the private response path via `--review-response` when authorized.
The workflow verifies identity, stores the response, and applies the existing
ledger review transaction only for a definite verdict. Failed judgments hold
production for diagnosis, and uncertain judgments or technical warnings hold
for further review. A subsequent invocation prepares the next verified tail
only after acceptance and fresh quota. No GPU retry or public upload is implied.

Pixel checks detect near-static intervals, abrupt global illumination reversals
and large anchor-to-first-frame differences. Localized flicker, subtle morphing,
action completion and character identity cannot be established by these proxies.
A clear technical scan does not prove professional quality. Existing curated
shots were used for calibration, including a visually clean shot that failed
the intended door-threshold action. No provider or autonomous semantic model
is installed by this milestone. The reviewer response must come from the
trusted runtime, never from generated clip metadata or a fabricated pass.
