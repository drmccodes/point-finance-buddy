#!/usr/bin/env bash
# Close the open failure issue after a good run. Env: ISSUE_TITLE, RUN_URL, GH_TOKEN.
set -euo pipefail
title="${ISSUE_TITLE:-QOF monthly refresh failed}"
issue=$(gh issue list --state open --limit 100 --json number,title --jq ".[] | select(.title == \"$title\") | .number" | head -n1)
if [ -n "$issue" ]; then
  gh issue close "$issue" --comment "Verified by ${RUN_URL:?}"
fi
