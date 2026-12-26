#!/usr/bin/env bash
# Publishes the recordings in new/ that change nothing and puts the others into the open pull request, or opens one.
# Runs in the "propose" job of record.yml.
set -euo pipefail
branch=recordings
open=$(bash tools/open.sh)

shopt -s nullglob
for file in new/*/*.json; do  # a single artifact comes without a folder of its own
  [[ $file == new/recording-* ]] || { echo "::error::$file is not in the folder of an artifact."; exit 1; }
done
add() {  # IMAGE/VERSION.json from fresh/ to data/
  if [ -e "data/$1" ]; then
    echo "::warning::data/$1 is there already and stays as it is."
  else
    mkdir -p "data/${1%/*}"
    cp "fresh/$1" "data/$1"
  fi
}
staged() { git add data && ! git diff --cached --quiet; }
commit() {
  git commit -m "Add recordings of $(git diff --cached --name-only | wc -l) releases"
}
mkdir fresh
for artifact in new/recording-*; do  # each job ran an image of a stranger: it may add recordings of that image, nothing else
  name=${artifact#new/recording-}
  for file in "$artifact/$name"/*.json; do
    mkdir -p "fresh/$name"
    cp "$file" "fresh/$name/"
  done
done

python3 site/settled.py data fresh > settled.txt
while read -r file; do
  [ -z "$file" ] || { add "$file"; rm "fresh/$file"; }
done < settled.txt
python3 site/build.py data reasons images.toml before  # nothing is published that the site cannot show
if staged; then
  commit
  git push origin HEAD:main
  gh workflow run pages.yml  # what a job pushes starts no workflow
fi

left=(fresh/*/*.json)
[ ${#left[@]} -gt 0 ] || exit 0
mkdir all
cp -r data/. all
if [ "$open" = 0 ]; then
  git switch -C "$branch"
else  # keep what somebody already added to the pull request
  git fetch origin "$branch"
  git switch -C "$branch" FETCH_HEAD
fi
for file in "${left[@]}"; do add "${file#fresh/}"; done
cp -r data/. all  # main can be ahead of the pull request
python3 site/build.py all reasons images.toml after
python3 site/summary.py before/api/index.json after/api/index.json > body.md

staged || exit 0
commit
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
