# Local reviewed web footage (experimental)
 
This does not scrape websites, invoke paid APIs, or bypass provider terms. Use
a permitted search tool or ChatGPT to find shot-specific source pages; unknown
rights remain references only. Acquire only using an authorized official
download route. Mixkit's site is useful for manual downloads, not automated
mass acquisition. No API key is necessary for the local handoff.

On a local Linux CPU environment with the existing pinned dependencies, export a
search plan from any existing JSON render specification:

    python -m creator_studio.web_handoff spec.json

Each pending request has the exact shot key, subject, narration and up to two
search terms. The key changes when the narration changes. Search results can be
recorded as pending references using `search_reference`; never promote an
extracted media URL automatically.

Place the already-downloaded media file and approved manifest in a private
working folder, not the repository. Sample schema (replace every placeholder):

    {
      "version": 1,
      "items": [
        {
          "shot_key": "COPY_EXACT_KEY_FROM_PLAN",
          "status": "operator_reviewed",
          "acquisition": "official_download",
          "restrictions_cleared": true,
          "source": "https://mixkit.co/free-stock-video/lens-focus-of-a-dslr-camera-2378/",
          "title": "Lens focus of a DSLR camera",
          "creator": "ACTUAL_CREATOR_OR_PROVIDER_ATTRIBUTION",
          "license": "Mixkit Stock Video Free License",
          "license_url": "https://mixkit.co/license/modal/videoFree/",
          "file": "lens.mp4",
          "sha256": "EXACT_LOWERCASE_SHA256_FROM_SHA256SUM"
        }
      ]
    }

Check the specific item's license, creator/attribution, restrictions and any
third-party rights before setting restrictions_cleared. This is an operator
attestation, not automated legal clearance. Record the actual creator where
available; do not invent one. The other accepted combinations are Pexels
License / https://www.pexels.com/license/, and Wikimedia Commons file pages
with CC0 / https://creativecommons.org/publicdomain/zero/1.0/ or CC-BY-4.0 /
https://creativecommons.org/licenses/by/4.0/. Other licenses remain pending.

Enable only for a local render with the offline semantic model configured:

    CREATOR_SEMANTIC_MODEL=/private/local/model CREATOR_WEB_HANDOFF=/private/media/manifest.json python -m creator_studio.demo /private/new-output --multi-shot

The demo also accepts --web-handoff. For any generic render, set the same
environment variables before invoking the existing engine. Handoff is disabled
in pinned cloud/compact modes and without a semantic model. The provider is
tried ahead of stock search, but does not override the actual sampled-frame
gate. A motion/interval policy may choose a different accepted clip. The source
file cannot be a link, remote URL or nested path. The manifest limits 30
entries, eight approved clips, 80 MiB each, 240 MiB aggregate, 128 KiB JSON.
The digest is checked on copied bytes before probing; format/codec, size and
complete edit duration are checked. Duplicate hashes are admitted only once.
The original source and creator, license, checksum, size and attestation are
included in selected-shot evidence. No unknown rights are accepted.

This handoff has not been validated as autonomous discovery or professional
production: offline regression uses generated moving fixtures and a stub
semantic scorer. The real single-clip diagnostic used a synthetic test tone.
Run the real model and Kokoro on a full documentary and independently review
the frames, voice, rights and timing before requesting user approval. No
artifact, deployment or publication is authorized by this feature.

## Experimental automatic Commons reference resolution

If the source is an exact Wikimedia Commons video file page, a local render
may opt into resolving that reference via the official MediaWiki API rather
than requiring the operator to download it first. Set both
`CREATOR_COMMONS=1` and `CREATOR_COMMONS_REFERENCES=1` in addition to the
existing local semantic model and manifest. Provide a normal
`reference_only` item from `search_reference` with its exact shot key.
No license or direct download URL from the search result is trusted.

The resolver admits only one exact file-namespace result, approved
Commons creator/license/restrictions metadata, the original upload hostname
and filename, native dimensions 480–3840, a bounded video MIME, a provider
SHA-1 and original byte count. Downloads must match both; SHA-256 is retained
as selected-shot provenance. The existing actual crop and three-frame
semantic check, interval/motion policy and fallback still apply. The total
new budget is four metadata lookups (two per shot), 256 KiB per response,
and 80 MiB cumulative admitted originals; no redirects or external URLs.
Only the API-provided original is used, not unverified transcodes.
Provider metadata is evidence, not independent legal clearance.
Other providers and unknown rights remain reference-only unless independently
approved through the manual handoff. This does not enable web fetching in
cloud/compact modes.

The CI reference fixture contains two searched source-page links for the
unchanged documentary narration. They are candidate inputs only, not
acceptance overrides or production topic-specific code. The same mechanism
works for arbitrary validated scripts. The final render must still reject
irrelevant footage and incomplete rights; the fixture may yield zero accepted
shots. No media is committed or uploaded.

### API tracking compatibility

The original MediaWiki imageinfo URL may append an official three-field UTM
tracking tuple. A strict resolver accepts only the observed exact tuple
(utm_source=commons.wikimedia.org, utm_campaign=imageinfo,
utm_content=original) or a query-free original. It removes the tuple before
download, rejects arbitrary/extra/duplicate/encoded parameters and fragments,
and verifies the original filename's storage shard. Content byte count and
SHA-1/SHA-256 checks, media probes and actual semantic gates remain unchanged.
The captured public response metadata fixture covers both original videos;
no source footage is stored in the repository.

### Experimental fixed composition for portrait footage

Local development only: `CREATOR_REFRAME_SELECTION=1` requires the existing motion and interval selection opt-ins. For sufficiently wide approved local handoff or exact Commons video, three failed visual-subject checks on the centered opening can trigger a fixed left or right crop of that same opening. Both subject and full narration must pass on every sampled frame. Context-only failures still use the original temporal search; a decode failure is not evidence of a missing subject. The alternative crops replace, rather than add to, the existing allowance of two alternate windows per clip and four per render. The selected anchor is shared by verification, source motion probing and FFmpeg export, and recorded as `source_crop_anchor` and in semantic/interval evidence. This is not a moving-camera effect or a guarantee of relevance. No additional downloads, rights exemptions, model threshold changes or cloud capabilities.

### Category-independent verified video discovery (experimental)

Local opt-in `CREATOR_COMMONS_VERIFIED_SEARCH=1` with Commons enabled and an actual semantic model replaces the automatic two-category video discovery calls, without changing photo discovery. One bounded official API search per shot retrieves fresh imageinfo (not arbitrary third-party search claims), reuses exact-reference identity, license and checksum checks, ranks by original subject and narration, and uses the same full output-crop semantic gate. Maximum 12 searches/render, 16 inspected results/search, 2 reserved candidates/search and 80 MiB cumulative reserved search bytes (separate from explicit handoff allowance). Verified download refuses bytes exceeding the exact declared size even without Content-Length. Older already-approved CC-BY versions may now be discovered; no expansion to unsupported licenses or unknown rights. Candidate reservations are conservative; failure to locate useful footage remains possible. Disabled by default and unavailable in cloud mode.
