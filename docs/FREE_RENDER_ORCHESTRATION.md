# Free multi-provider rendering — candidate

This layer reserves existing verified LTX shot bundles against trusted provider
observations. It is not a cloud adapter, account manager, or billing API.
The original LTX bundle digest, graph, anchor, model profile and final frame
remain the continuity contract regardless of execution provider.

## Dispatch flow
1. A provider-specific adapter or operator verifies permission for the intended
   production workload, an enforceable zero-out-of-pocket limit, compatible
   model/profile, actual availability, and current free quota. Translate quota
   units (including multi-device multipliers and setup) conservatively.
2. Supply a ProviderSnapshot with exact evidence references, observed time,
   expected queue/setup/render durations and required quota. Take no credentials
   from the snapshot. Router.reserve_bundle validates the existing bundle and
   atomically chooses the lowest estimated completion time among eligible
   providers. On no match it holds; it never allocates.
3. Only the adapter may submit the reserved attempt. Record the exact provider
   job identity with mark_submitted. Ambiguous submission or timeout must
   become mark_unknown; no duplicate or automatic retry while unknown.
4. After exact provider terminal result and receipt verification use mark_review.
   Independently verify the video bytes and visual quality, then
   accept_reviewed. If a provider proves terminal no-render/no-allocation,
   close_unrendered allows a new reservation on another eligible provider.
   Do not close an unknown job merely because of elapsed time.
5. Package the next shot with the existing LTX package workflow; the
   reservation checks the accepted predecessor MP4 hash and decoded final
   frame hash. Independent jobs may run on other providers; dependent jobs
   cannot render before their exact predecessor is accepted.

## Candidate providers (no account activation in this change)
- Hugging Face ZeroGPU: investigate eligible Gradio Space, current free
  quota, exact model support, rights, GPU timeout and intended use.
  https://huggingface.co/docs/hub/spaces-zerogpu
- Kaggle: bounded legitimate ML evaluation only unless explicitly confirmed
  permitted for the production workload; never assume its free quota permits
  repeat production rendering. https://www.kaggle.com/aup
- Colab: free interactive experimentation only within published restrictions;
  no distributed free worker or remote control. https://research.google.com/colaboratory/faq.html
- Modal: conditional, requires explicit user decision on payment method;
  do not activate without verified spend limit and adequate applicable credits.
  https://modal.com/docs/guide/budgets
- Other providers: register a snapshot only after actual compatibility, usage
  rights, quotas and account spend protections are independently verified.

No provider is enabled by default. Actual GPU render benchmarks, model
compatibility and vendor-specific adapters remain future gates. Operator
attestations are not cryptographic provider certificates. SQLite is a
single-host persistent ledger, not a distributed database. A reservation is
not a provider receipt. Seven CPU-only tests exercise the routing state
machine, not video quality or provider integration.
