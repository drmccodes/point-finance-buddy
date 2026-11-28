# Point Finance Buddy

England GMS QOF full-achievement estimates. The 2026/27 schedule uses £227.95 per point, with CPI and the applicable register or cervical target-population factor. The full-year gross value precedes deduction of aspiration payments. It assumes every point in the schedule is earned.

The current schedule reconciles Annex D to 582 points and fingerprints the principal SFE plus amendments 1 to 4. Amendment 4 adds the childhood immunisation improvement thresholds without increasing the maximum points. The public NHS list-size snapshot is a proxy when the January contractual snapshot is pending. The cervical factor uses the published female population aged 25 to 64. The rules record the January 2026 CQRS average of 10,295 as the 2026/27 denominator. The base SFE describes that number alongside an inconsistent year label.

## Prevalence and validation

The estimator uses published national prevalence as its central disease factor. The weighted register ratio approximates the CQRS adjustment. M0 (national) and M1 (size groups) were compared using 2023/24 to 2025/26 public releases, with each training year preceding its holdout. Holdout forecasts use the public January list size known before year end. Current points and cash rate are projected onto historical register counts so these figures measure a synthetic payment proxy in today's terms.

Each historical practice supplies one joint observation across 11 comparable registers. Intervals use the within-size-group 10th and 90th percentiles of the resulting subtotal. The range covers 300 of 582 points. Indicators requiring a changed or unavailable register (including deduplicated groups, the changed obesity register and HFrEF) use a national-average scenario outside the range. Population-only and cervical values use the published population data where available.

## Refresh

Run `python3 update.py` from the repository root. It discovers official downloads, fingerprints them, skips unchanged inputs, and publishes a content-addressed bundle plus `data/latest.json`. Successful GitHub workflow runs leave a timestamp even when source data is unchanged. A changed or missing SFE ruleset, unexpected source, inconsistent point total, or degraded backtest fails the run before publication. Future SFE versions require a reviewed rules file with pinned documents. New legislation is withheld until that file is available.

The public repository workflow runs on 5 April, 5 September and 20 January, and accepts manual dispatch. Standard public runners keep this workflow independent of application builds. The NHS Digital website refused requests from GitHub-hosted runners. The London-placed publication Worker streams the two allowlisted NHS release indexes, dated pages and matching official ZIP exports. It uses fixed NHS origins and accepts no request credentials or query parameters. Published bundles retain the official source URLs and hash the archive contents. GitHub may suspend idle schedules. For independent dispatch, install a private GitHub App on this repository alone with **Actions: read and write**, then set `GITHUB_APP_ID`, `GITHUB_INSTALLATION_ID` and the PEM as `GITHUB_APP_PRIVATE_KEY` in the scheduler Worker. Its installation token is minted only when needed. A fine-grained repository token with **Actions: write** can instead be stored as `GITHUB_ACTIONS_TOKEN` and needs renewal when it expires. Its bounded weekly checks dispatch only when the current window has no successful or running workflow. GitHub Actions records failures and can notify the repository owner via their workflow notification settings.

To roll back within a year, restore `data/latest.json` from a known-good commit and commit that pointer. The immutable bundle remains available. Check the pointer against its SHA-256 filename before committing. RALPH loads the indexed bundle live and verifies its SHA-256, so routine updates and rollback use no application deployment.

`python3 -m unittest discover` verifies calculation and publication integrity. `node --test scheduler/worker.test.mjs` verifies dispatch and retry logic.
