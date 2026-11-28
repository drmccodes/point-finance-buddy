#!/usr/bin/env bash
# One issue per financial year whose data is on staging and waiting for approval. Env: YEAR, GH_TOKEN, ASSIGNEE.
set -euo pipefail
year="${YEAR:?}"
assignee="${ASSIGNEE:-drmccodes}"
label="approve-for-app"
title="QOF $year/$(printf '%02d' $(( (year + 1) % 100 ))) data ready for review on staging"
gh label create "$label" --color 1d76db --description "Publish this QOF data to the live app" 2>/dev/null || true
issue=$(gh issue list --state open --limit 100 --json number,title --jq ".[] | select(.title == \"$title\") | .number" | head -n1)
if [ -z "$issue" ]; then
  gh issue create --title "$title" --assignee "$assignee" --body "@$assignee The new financial year's QOF finance data has passed validation and is live on **staging only**. Check the QOF Readiness financial estimate on staging. If it looks right, add the label \`$label\` to this issue and the live app switches to it within a minute. The RALPH QOF list for that year (points and thresholds) is then prepared automatically by a daily database job, usually overnight. Until you approve, the app keeps showing the previous year."
fi
