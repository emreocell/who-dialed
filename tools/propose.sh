#!/usr/bin/env bash
# Puts the recordings in new/ into the open pull request, or opens one. Runs in the "propose" job of record.yml.
set -euo pipefail
branch=recordings
open=$(bash tools/open.sh)

python3 site/build.py data reasons images.toml before
if [ "$open" = 0 ]; then
  git switch -C "$branch"
else  # keep what somebody already added to the pull request
  git fetch origin "$branch"
  git switch -C "$branch" FETCH_HEAD
fi
shopt -s nullglob
for file in new/*/*.json; do  # a single artifact comes without a folder of its own
  [[ $file == new/recording-* ]] || { echo "::error::$file is not in the folder of an artifact."; exit 1; }
done
for artifact in new/recording-*; do  # each job ran an image of a stranger: it may add recordings of that image, nothing else
  name=${artifact#new/recording-}
  for file in "$artifact/$name"/*.json; do
    target=data/$name/${file##*/}
    if [ -e "$target" ]; then
      echo "::warning::$target is there already and stays as it is."
    else
      mkdir -p "data/$name"
      cp "$file" "$target"
    fi
  done
done
python3 site/build.py data reasons images.toml after
python3 site/summary.py before/api/index.json after/api/index.json > body.md

git add data
git diff --cached --quiet && exit 0
git commit -m "Add recordings of $(git diff --cached --name-only | wc -l) releases"
if [ "$open" = 0 ]; then
  git push --force origin "$branch"  # what is left of an earlier pull request
  gh pr create --head "$branch" --title "New recordings" --body-file body.md || {
    echo "::error::If GitHub refused the pull request: Settings > Actions > General > Allow GitHub Actions to create and approve pull requests."
    exit 1
  }
else
  git push origin "$branch"
  gh pr edit "$open" --body-file body.md
fi
