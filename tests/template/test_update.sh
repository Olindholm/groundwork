#!/usr/bin/env bash
# Tests that updates reach existing projects and keep their changes, by releasing a changed copy of
# the latest commit. Needs uv.
set -euo pipefail

root=$(cd "$(dirname "$0")/../.." && pwd)
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
export GIT_AUTHOR_NAME=Test GIT_AUTHOR_EMAIL=test@example.com
export GIT_COMMITTER_NAME=Test GIT_COMMITTER_EMAIL=test@example.com

failed=0
check() { # NAME COMMAND...
  local name=$1
  shift
  if "$@" >/dev/null 2>&1; then echo "ok   $name"; else echo "FAIL $name"; failed=1; fi
}
# shellcheck disable=SC2329 # Called through check.
not() { ! "$@"; }
commit() { # DIRECTORY
  git -C "$1" add --all
  git -C "$1" commit --quiet --message "Change"
}
generate() { # TYPE
  uvx copier copy --quiet --defaults -d name=example -d description=Example -d type="$1" \
    -d copyright_holder="Ada Lovelace" "$dir/groundwork" "$dir/$1"
  git -C "$dir/$1" init --quiet
  commit "$dir/$1"
}
update() { # DIRECTORY [OPTION...]
  (cd "$dir/$1" && uvx copier update --quiet --defaults "${@:2}")
}

git clone --quiet "$root" "$dir/groundwork"
template=$dir/groundwork/template
# As in earlier versions, where a shell script decided on releases.
mv "$template/scripts/release.py" "$template/.github/scripts/release.sh"
commit "$dir/groundwork"
git -C "$dir/groundwork" tag v100.0.0
generate python
generate generic

# The projects make the changes that most projects make.
for type in python generic; do
  sed -i 's/^Example$/Draws charts.\n\n## Usage\n\nRun it./' "$dir/$type/README.md"
  rm "$dir/$type/AGENTS.md"
done
sed -i -e 's/^dependencies = \[\]/dependencies = ["numpy>=2"]/' \
  -e 's/^dev = .*/dev = [{ include-group = "groundwork" }, "pytest-asyncio==1.2.0"]/' \
  "$dir/python/pyproject.toml"
echo "COLOR = 1" >"$dir/python/src/example/__init__.py"
commit "$dir/python"
commit "$dir/generic"

# The template changes the same files.
mkdir -p "$template/scripts"
mv "$template/.github/scripts/release.sh" "$template/scripts/release.py"
sed -i 's/^Licensed under/Released under/' "$template/README.md.jinja"
sed -i -e 's/^requires-python = .*/requires-python = ">=3.99"/' \
  -e 's/"\(mypy\|pytest\|sphinx\|setuptools\)==.*"/"\1==99.0"/' "$template/pyproject.toml.jinja"
echo "Be nice." >>"$template/AGENTS.md"
echo "TEMPLATE = 1" >>"$template/src/[[ package ]]/__init__.py.jinja"
echo "# TEMPLATE" >>"$template/tests/[[ package ]]/test_import.py.jinja"
commit "$dir/groundwork"
git -C "$dir/groundwork" tag v100.1.0

for type in python generic; do
  update "$type"
  check "$type: no conflicts" not grep -rE "^(<<<<<<<|>>>>>>>)" "$dir/$type" --exclude-dir=.git
  check "$type: README.md is updated" grep "^Released under" "$dir/$type/README.md"
  check "$type: README.md keeps changes" grep "^Draws charts" "$dir/$type/README.md"
  check "$type: deleted files stay deleted" test ! -e "$dir/$type/AGENTS.md"
done
check "python: pyproject.toml is updated" grep '">=3.99"' "$dir/python/pyproject.toml"
check "python: pyproject.toml keeps dependencies" grep "numpy>=2" "$dir/python/pyproject.toml"
for tool in mypy pytest sphinx setuptools; do
  check "python: $tool is updated" grep "\"$tool==99.0\"" "$dir/python/pyproject.toml"
done
check "python: pyproject.toml keeps its own tools" \
  grep '^dev = .*"pytest-asyncio==1.2.0"' "$dir/python/pyproject.toml"
check "python: code is never updated" not grep -r TEMPLATE "$dir/python/src" "$dir/python/tests"
check "python: gets new scripts" test -e "$dir/python/scripts/release.py"
check "python: scripts that the template removed are removed" \
  test ! -e "$dir/python/.github/scripts/release.sh"
check "generic: gets no scripts for releases" test ! -e "$dir/generic/scripts"
check "generic: gets no pyproject.toml" test ! -e "$dir/generic/pyproject.toml"

commit "$dir/python"
update python -d license=MIT
check "new license: in README.md" grep --fixed-strings "[MIT](LICENSE.md)" "$dir/python/README.md"
check "new license: in pyproject.toml" grep 'license = "MIT"' "$dir/python/pyproject.toml"
check "new license: no conflicts" not grep -rE "^(<<<<<<<|>>>>>>>)" "$dir/python" --exclude-dir=.git

exit "$failed"
