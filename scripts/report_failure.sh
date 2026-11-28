#!/usr/bin/env bash
# Open or update ONE assigned issue for a failed run. Env: ISSUE_TITLE, RUN_URL, ASSIGNEE, GH_TOKEN.
set -euo pipefail
title="${ISSUE_TITLE:-QOF monthly refresh failed}"
assignee="${ASSIGNEE:-drmccodes}"
body="@$assignee The QOF workflow failed. Review the run: ${RUN_URL:?}. The last validated bundle remains available."
issue=$(gh issue list --state open --limit 100 --json number,title --jq ".[] | select(.title == \"$title\") | .number" | head -n1)
if [ -n "$issue" ]; then
  gh issue comment "$issue" --body "$body"
else
  gh issue create --title "$title" --body "$body" --assignee "$assignee"
fi
