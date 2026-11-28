# Point Finance Buddy

England GMS QOF full-achievement estimates. The 2026/27 schedule uses £227.95 per point, with CPI and the applicable register or cervical target-population factor. The full-year gross value precedes deduction of aspiration payments. It assumes every point in the schedule is earned.

The current schedule reconciles Annex D to 582 points and fingerprints the principal SFE plus amendments 1 to 4. Amendment 4 adds the childhood immunisation improvement thresholds without increasing the maximum points. The November NHS England guidance uses AST014 and AST015 where Annex D lists AST012 and AST007. The schedule retains both references and counts their points once. The public NHS list-size snapshot is a proxy when the January contractual snapshot is pending. The cervical factor uses the published female population aged 25 to 64. The rules record the January 2026 CQRS average of 10,295 as the 2026/27 denominator. The base SFE describes that number alongside an inconsistent year label.

## Prevalence and validation

The estimator uses published national prevalence as its central disease factor. The weighted register ratio approximates the CQRS adjustment. M0 (national) and M1 (size groups) were compared using 2023/24 to 2025/26 public releases, with each training year preceding its holdout. Holdout forecasts use the public January list size known before year end. Current points and cash rate are projected onto historical register counts so these figures measure a synthetic payment proxy in today's terms.

Each historical practice supplies one joint observation across 11 comparable registers. Intervals use the within-size-group 10th and 90th percentiles of the resulting subtotal. The range covers 300 of 582 points. Indicators requiring a changed or unavailable register (including deduplicated groups, the changed obesity register and HFrEF) use a national-average scenario outside the range. Population-only and cervical values use the published population data where available.

## Refresh

Run `python3 update.py` from the repository root. It discovers official downloads, fingerprints them, skips unchanged inputs, and publishes a content-addressed bundle plus `data/latest.json`. Successful GitHub workflow runs leave a timestamp even when source data is unchanged. A changed or missing SFE ruleset, unexpected source, inconsistent point total, or degraded backtest fails the run before publication. Future SFE versions require a reviewed rules file with pinned documents. New legislation is withheld until that file is available.

The independent scheduler uses a private GitHub App with Actions read/write on this repository and a Cloudflare Browser Run binding (`NHS_BROWSER`). The Worker obtains fresh links from the two official NHS Digital publication indexes and the relevant release pages, then dispatches `refresh.yml` with a dated, bounded link manifest. GitHub downloads the official ZIPs directly. The manifest contains public links only, never credentials or archive data. A manual or Work Mode invocation can still run `python3 update.py` without a manifest when its network can access the publication pages.

The App diagnostic on 28 November 2026 verified both the corrected QOF 2025/26 ZIP and November 2026 practice list-size ZIP, including ZIP CRCs and SHA-256 matches with the current bundle. See [run 46150653589](https://github.com/drmccodes/point-finance-buddy/actions/runs/46150653589).

The intended routine schedule is 09:30 Europe/London on 5 April, 5 September and 20 January; weekly retry slots within those months are skipped when an update has already succeeded or is running. The deployed schedule must not be activated until the complete App-triggered refresh is verified. Keep the existing Work fallback active until cutover. Missing rules for a new financial year or changed SFE documents still require a reviewed ruleset; no unreviewed legal changes are published. A failed run preserves the last verified bundle.

To roll back within a year, restore `data/latest.json` from a known-good commit and commit that pointer. The immutable bundle remains available. Check the pointer against its SHA-256 filename before committing. RALPH loads the indexed bundle live and verifies its SHA-256, so routine updates and rollback use no application deployment.

`python3 -m unittest discover` verifies calculation and publication integrity. `node --test scheduler/worker.test.mjs` verifies dispatch and retry logic.
