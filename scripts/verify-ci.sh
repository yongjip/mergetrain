#!/usr/bin/env bash
# Post-push verify hook: confirm GitHub Actions accepted the SHA we just pushed.
#
# mergetrain gates run on one machine, so they cannot see the Windows, Intel macOS
# and Linux checks that only CI runs. Without this hook a deploy that
# breaks such a leg lands silently -- `main` stayed red for two days that way
# after the demo command landed. A failure here is recorded as a post-push
# verify warning against the deployed job rather than as a failed deploy: the
# push already happened, so the honest outcome is "landed, and CI disagrees".
#
# Exit 75 (EX_TEMPFAIL) when CI cannot give a verdict.
set -euo pipefail

wait_seconds="${MERGETRAIN_CI_WAIT_SECONDS:-900}"
poll_seconds="${MERGETRAIN_CI_POLL_SECONDS:-15}"
workflow="${MERGETRAIN_CI_WORKFLOW:-ci.yml}"
sha="$(git rev-parse HEAD)"

unknown() {
  echo "verify-ci: $* for ${sha}"
  exit 75
}

command -v gh >/dev/null 2>&1 || unknown "gh is not installed"
gh auth token >/dev/null 2>&1 || unknown "gh has no credentials"

echo "verify-ci: waiting up to ${wait_seconds}s for ${workflow} on ${sha}"
deadline=$(($(date +%s) + wait_seconds))

while :; do
  run="$(
    gh run list --commit "$sha" --workflow "$workflow" --event push --limit 1 \
      --json status,conclusion,url,databaseId \
      --jq '.[0] | select(. != null) | [.status, (.conclusion // ""), .url, .databaseId] | join("|")'
  )" || unknown "cannot query ${workflow}"

  IFS='|' read -r status conclusion url run_id <<< "$run"
  if [ "$status" = completed ]; then
    echo "verify-ci: ${workflow} concluded ${conclusion} for ${sha} ${url}"
    case "$conclusion" in
      success) exit 0 ;;
      failure)
        # GitHub can report workflow failure when all remaining jobs were
        # cancelled before a hosted runner became available.
        failed=$(gh run view "$run_id" --json jobs \
          --jq '[.jobs[] | select(.conclusion == "failure")] | length') \
          || unknown "cannot inspect ${workflow} jobs"
        [ "$failed" -gt 0 ] || unknown "no confirmed job failure in ${workflow}"
        exit 1
        ;;
      *) unknown "no definitive result from ${workflow}" ;;
    esac
  fi

  if [ "$(date +%s)" -ge "$deadline" ]; then
    unknown "${workflow} ${status:-not found} after ${wait_seconds}s ${url}"
  fi
  sleep "$poll_seconds"
done
