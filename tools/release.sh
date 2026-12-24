#!/usr/bin/env bash
# Cut a release commit and tag: bump the version, prepend the changelog from
# conventional commits, and run every gate. Pushing the tag publishes it.
#
#   tools/release.sh            # beta: 2026.12.24b1, then b2 the same day
#   tools/release.sh --stable   # stable: 2026.12.24.1, then .2 the same day
#
# The version is today's date in Brisbane plus that day's release number.
# Months and days are not zero-padded because PyPI strips the padding.
set -euo pipefail
cd "$(dirname "$0")/.."

case "${1:-}" in
    "") sep=b ;;
    --stable) sep=. ;;
    *) echo "usage: tools/release.sh [--stable]" >&2; exit 1 ;;
esac

[[ -z $(git status --porcelain) ]] || { echo "worktree not clean" >&2; exit 1; }
# --no-prune keeps local release tags that are not pushed yet.
git fetch -q --no-prune --tags origin

today=$(TZ=Australia/Brisbane date +%Y.%-m.%-d)
n=1
while git rev-parse -q --verify "refs/tags/v$today$sep$n" >/dev/null; do n=$((n + 1)); done
version="$today$sep$n"
tag="v$version"

printf '__version__ = "%s"\n' "$version" > src/betwatch/__about__.py
uv run git-cliff --unreleased --tag "$tag" --prepend CHANGELOG.md
bash tools/check.sh

git add src/betwatch/__about__.py CHANGELOG.md
git commit -q -m "chore(release): $tag"
git tag -a "$tag" -m "$tag"
echo "tagged $tag; publish with: git push origin HEAD $tag"
