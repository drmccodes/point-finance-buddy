# Point Finance Buddy

England GMS QOF full-achievement estimates. The 2026/27 schedule uses £227.95 per point, with CPI and the applicable register or cervical target-population factor. The full-year gross value precedes deduction of aspiration payments. It assumes every point in the schedule is earned.

The current schedule reconciles Annex D to 582 points and fingerprints the principal SFE plus amendments 1 to 4. Amendment 4 adds the childhood immunisation improvement thresholds without increasing the maximum points. The November NHS England guidance uses AST014 and AST015 where Annex D lists AST012 and AST007. The schedule retains both references and counts their points once. The public NHS list-size snapshot is a proxy when the January contractual snapshot is pending. The cervical factor uses the published female population aged 25 to 64. The rules record the January 2026 CQRS average of 10,295 as the 2026/27 denominator. The base SFE describes that number alongside an inconsistent year label.

## Prevalence and validation

The estimator uses published national prevalence as its central disease factor. The weighted register ratio approximates the CQRS adjustment. M0 (national) and M1 (size groups) were compared using 2023/24 to 2025/26 public releases, with each training year preceding its holdout. Holdout forecasts use the public January list size known before year end. Current points and cash rate are projected onto historical register counts so these figures measure a synthetic payment proxy in today's terms.

Each historical practice supplies one joint observation across 11 comparable registers. Intervals use the within-size-group 10th and 90th percentiles of the resulting subtotal. The range covers 300 of 582 points. Indicators requiring a changed or unavailable register (including deduplicated groups, the changed obesity register and HFrEF) use a national-average scenario outside the range. Population-only and cervical values use the published population data where available.

## Refresh

One GitHub Actions workflow runs on the 20th of each month at 09:37 UTC, or manually. It discovers NHS publication links via Cloudflare Browser Run, downloads NHS ZIPs directly, fingerprints inputs, validates calculations and publishes a content-addressed bundle when needed. The January contractual population snapshot stays fixed once available. A small status/last-check.json receipt records successful or review-blocked checks and helps prevent GitHub's 60-day public-repository inactivity suspension.

Setup: add repository variable CLOUDFLARE_ACCOUNT_ID and Actions secret CLOUDFLARE_BROWSER_TOKEN (account-scoped Browser Run Edit permission only). Enable Settings > Actions > General > Allow GitHub Actions to create and approve pull requests, if permitted. The workflow creates PRs but never approves or merges them. Watch Issues and Pull requests and enable email notifications on GitHub. No GitHub App, Worker scheduler or external AI task is necessary.

Changed SFE documents or a new SFE year open a review PR with official document hashes, without changing published estimates. A reviewer must implement or update and merge the reviewed rules file; merging an evidence-only PR is not approval. Failed runs open or update an assigned issue and preserve the last verified bundle.

Run python3 -m unittest discover to test the engine and listing adapter. python3 monthly.py uses the Browser Run credential. python3 update.py supports direct discovery where the NHS pages are accessible. To roll back, restore a known-good data/latest.json pointer; RALPH validates the immutable bundle SHA-256. No application deployment is needed.

## Reliability notes

Downloads and Browser Run calls retry transient HTTP and network failures with backoff; permanent errors fail the run and open the failure issue. The publish step rebases and retries if main moved during the run. If the calculation code changes, bump `methodology` in `update.py` so the next run republishes (unchanged inputs otherwise keep the existing bundle).

To rehearse the review PR and failure issue without publishing anything, run the workflow manually with `rehearsal` ticked. It opens a clearly labelled fixture PR and issue (assigned to the owner, so GitHub emails the owner), checks they are reused on a second call, then closes and deletes them.

## Staging first, then approval

`data/latest.json` is written by every verified refresh and is what staging previews. `data/approved.json` is what the live app reads. A routine refresh of the year the app already shows is promoted automatically. A different financial year stays on staging: the run opens one issue, "QOF 2027/28 data ready for review on staging", assigned to the owner (GitHub emails the owner). Checking staging and adding the label `approve-for-app` to that issue runs `approve.yml`, which moves `approved.json` to the new year and closes the issue. Only the repository owner's label is honoured.

After approval, RALPH prepares the new year's QOF points and thresholds itself: a daily database job (three entries from 03:30 UTC) reads only `approved.json` and its SHA-256-named bundle from this public repo, validates them against a strict schema and applies the year all or nothing. It stops and records a reason if the schedule contains a code the catalogue has never held.
