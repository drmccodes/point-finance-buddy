#!/usr/bin/env bash
# One issue per financial year whose data is on staging and waiting for approval. Env: YEAR, GH_TOKEN, ASSIGNEE.
set -euo pipefail
year="${YEAR:?}"
assignee="${ASSIGNEE:-drmccodes}"
title="QOF $year/$(printf '%02d' $(( (year + 1) % 100 ))) data ready for review on staging"
issue=$(gh issue list --state open --limit 100 --json number,title --jq ".[] | select(.title == \"$title\") | .number" | head -n1)
if [ -z "$issue" ]; then
  gh issue create --title "$title" --assignee "$assignee" --body "@$assignee New QOF data for $year/$(printf '%02d' $(( (year + 1) % 100 ))) has passed validation and is on **staging only**. Go to your Superadmin platform > QOF catalogue to review the changes and press Approve. Approving updates the QOF points and thresholds and switches the live app's finance estimate to this year. You can close this issue afterwards. Until you approve, the app keeps showing the previous year."
fi
