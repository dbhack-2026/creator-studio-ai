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
