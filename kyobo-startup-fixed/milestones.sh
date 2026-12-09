#!/usr/bin/env bash
# Source this file in the persistent QA runner.
milestone() {
  local stage="$1" state="$2" detail="${3:-}" sha="${QA_PATCH_SHA:-$GITHUB_SHA}"
  local root="$RUNNER_TEMP/kyobo-startup-fixed"
  mkdir -p "$root"
  printf '%s\t%s\t%s\t%s\n' "$(date -u +%FT%TZ)" "$stage" "$state" "$detail" >> "$root/milestones.tsv"
  printf 'MILESTONE %s %s %s\n' "$stage" "$state" "$detail"
  printf '| %s | %s | %s |\n' "$stage" "$state" "$detail" >> "$GITHUB_STEP_SUMMARY"
  if [ -n "${QA_STATUS_TOKEN:-}" ]; then
    python3 - "$stage" "$state" "$detail" <<'PY' | curl --fail-with-body --silent --show-error --retry 2 -X POST -H "Authorization: Bearer $QA_STATUS_TOKEN" -H "Content-Type: application/json" --data-binary @- "$GITHUB_API_URL/repos/$GITHUB_REPOSITORY/statuses/$sha" >/dev/null || echo MILESTONE_PUBLISH_FAILED
import json,sys,os
stage,state,detail=sys.argv[1:]
print(json.dumps(dict(state=state,context="kyobo/qa/"+stage,description=detail[:140] or state,target_url=os.environ["GITHUB_SERVER_URL"]+"/"+os.environ["GITHUB_REPOSITORY"]+"/actions/runs/"+os.environ["GITHUB_RUN_ID"])))
PY
  fi
}
run_milestone() {
  local stage="$1"; shift
  milestone "$stage" pending "started"
  local rc=0
  "$@" || rc=$?
  if [ "$rc" -eq 0 ]; then milestone "$stage" success "exit 0"; else milestone "$stage" failure "exit $rc"; fi
  return "$rc"
}
