#!/usr/bin/env bash
# Keep exactly ONE open issue while the new year's SFE is unpublished. Silent if it already exists.
set -euo pipefail
title="${ISSUE_TITLE:-New SFE needed for the new financial year}"
assignee="${ASSIGNEE:-drmccodes}"
issue=$(gh issue list --state open --limit 100 --json number,title --jq ".[] | select(.title == \"$title\") | .number" | head -n1)
if [ -z "$issue" ]; then
  gh issue create --title "$title" --assignee "$assignee" --body "@$assignee The new financial year has started and the official GMS SFE for it is not on GOV.UK yet. The last validated bundle is still served and nothing has failed. The monthly run will open a review PR with the official documents as soon as they appear; this issue closes itself once the new rules are merged and published."
fi
