#!/usr/bin/env bash
# Open (once) a pull request carrying official SFE evidence for human review.
# Never changes published data. Re-running is safe: an open PR or an existing
# branch is reused. Env: PENDING, BRANCH_PREFIX, TITLE_PREFIX, ASSIGNEE, GH_TOKEN.
set -euo pipefail
pending="${PENDING:-pending-sfe.json}"
prefix="${BRANCH_PREFIX:-review}"
assignee="${ASSIGNEE:-drmccodes}"
year=$(python3 -c 'import json,sys; print(int(json.load(open(sys.argv[1]))["year"]))' "$pending")
digest=$(sha256sum "$pending" | cut -c1-16)
branch="$prefix/sfe-$year-$digest"
proposal="proposals/sfe-$year-$digest.json"

existing=$(gh pr list --head "$branch" --state open --json number --jq '.[0].number // empty')
if [ -n "$existing" ]; then
  echo "Review already open: #$existing"
  exit 0
fi
if [ -f "$proposal" ]; then
  echo "Evidence is already on main; reviewed rules are still missing or outdated."
  exit 1
fi
git config user.name >/dev/null || git config user.name github-actions
git config user.email >/dev/null || git config user.email '41898282+github-actions[bot]@users.noreply.github.com'
if git ls-remote --exit-code --heads origin "$branch" >/dev/null; then
  git fetch origin "$branch"
  git switch -c "$branch" FETCH_HEAD
  cmp "$pending" "$proposal"
else
  git switch -c "$branch"
  mkdir -p proposals
  cp "$pending" "$proposal"
  git add "$proposal"
  git commit -m "Propose SFE $year evidence for review"
  git push origin "$branch"
fi
gh pr create --base main --head "$branch" --assignee "$assignee" \
  --title "${TITLE_PREFIX:-}Review SFE $year financial rules" \
  --body "@$assignee: Review the official evidence in this PR, implement or update rules/$year.json with verified indicator mappings and document hashes, and merge only after checking it. Merging this evidence-only PR does not approve the rules. No new bundle is published until reviewed rules match official sources. Merging a reviewed rules change automatically runs the refresh."
