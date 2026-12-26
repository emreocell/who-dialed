#!/usr/bin/env bash
# Prints the number of the open pull request with recordings, or 0. A branch of the same name in a fork is not ours.
gh pr list --head recordings --state open --json number,isCrossRepository \
  --jq '[.[] | select(.isCrossRepository | not) | .number][0] // 0'
