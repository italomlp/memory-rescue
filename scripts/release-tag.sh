#!/usr/bin/env bash
set -euo pipefail

tag=${1:?missing tag}
retry=${2:?missing retry choice}
[[ $tag =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo 'Invalid tag' >&2; exit 1; }
[[ $retry == true || $retry == false ]] || { echo 'Invalid retry choice' >&2; exit 1; }

set +e
git ls-remote --exit-code --refs origin "refs/tags/$tag" >/dev/null
status=$?
set -e
if [[ $status == 0 ]]; then
  [[ $retry == true ]] || { echo 'Tag already exists; choose retry only after investigating' >&2; exit 1; }
  git fetch --no-tags origin "refs/tags/$tag:refs/tags/$tag"
  [[ $(git cat-file -t "refs/tags/$tag") == tag ]] || { echo 'Existing tag is not annotated' >&2; exit 1; }
  [[ $(git rev-parse "refs/tags/$tag^{}") == $(git rev-parse HEAD) ]] || { echo 'Existing tag points to a different commit' >&2; exit 1; }
elif [[ $status == 2 ]]; then
  [[ $retry == false ]] || { echo 'Cannot retry: tag does not exist' >&2; exit 1; }
  git config user.name 'github-actions[bot]'
  git config user.email '41898282+github-actions[bot]@users.noreply.github.com'
  git tag -a "$tag" -m "Memory Rescue ${tag#v}"
  git push origin "refs/tags/$tag"
else
  echo 'Could not inspect remote tags' >&2
  exit 1
fi
