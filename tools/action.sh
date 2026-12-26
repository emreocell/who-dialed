#!/usr/bin/env bash
# The step behind action.yml. Inputs arrive as environment variables, so none of them is read as code.
set -ufo pipefail
options=($OPTIONS)  # split at spaces and line breaks; set -f keeps a * as it is
for site in $ALLOW; do options+=(--allow "$site"); done

result=$(mktemp)
python3 -P -m who_dialed compare "$OLD" "$NEW" --minutes "$MINUTES" ${options[@]+"${options[@]}"} 2>&1 | tee "$result"
status=$?

{
  echo "### Whom does the new build contact?"
  echo
  sed 's/^/    /' "$result"
} >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
if [ "$status" = 3 ]; then
  echo "::error::The new build contacts a site that the old one does not. If that is wanted, name the site in the input allow."
fi
exit "$status"
