#!/usr/bin/env bash
# Tests the license that projects get, by generating them from the latest commit. Needs uv.
set -euo pipefail

root=$(cd "$(dirname "$0")/../.." && pwd)
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT

failed=0
check() { # NAME COMMAND...
  local name=$1
  shift
  if "$@" >/dev/null 2>&1; then echo "ok   $name"; else echo "FAIL $name"; failed=1; fi
}
# shellcheck disable=SC2329 # Called through check.
not() { ! "$@"; }
generate() { # DIRECTORY TYPE [OPTION...]
  uvx copier copy --quiet --defaults --vcs-ref=HEAD -d name=example -d description=Example \
    -d type="$2" "${@:3}" "$root" "$dir/$1" 2>"$dir/error"
}
# shellcheck disable=SC2329
same_text() { # DIRECTORY FILE
  diff "$dir/$1/LICENSE.md" <(echo "$(<"$dir/licenses/$2")")
}

pinned=$(git -C "$root" rev-parse HEAD:licenses)
git init --quiet "$dir/licenses"
git -C "$dir/licenses" fetch --quiet --depth=1 \
  "$(git config --file "$root/.gitmodules" submodule.licenses.url)" "$pinned"
git -C "$dir/licenses" reset --quiet --hard FETCH_HEAD

generate default generic
check "default: GPL-3.0-only" grep --fixed-strings "[GPL-3.0-only](LICENSE.md)" "$dir/default/README.md"
check "GPL-3.0: has the original text" same_text default gnu-gpl-v3.0.md
check "GPL-3.0: doesn't ask for a name" not grep copyright "$dir/default/.copier-answers.yml"

generate later python -d license=GPL-3.0-or-later -d git_name="Ada Lovelace"
check "or later: same text" cmp "$dir/default/LICENSE.md" "$dir/later/LICENSE.md"
check "or later: in the package" grep 'license = "GPL-3.0-or-later"' "$dir/later/pyproject.toml"
check "or later: in the documentation" grep "v3.0 or later" "$dir/later/docs/license.rst"
check "documentation has the author" grep 'author = "Ada Lovelace"' "$dir/later/docs/conf.py"

generate apache generic -d license=Apache-2.0
check "Apache-2.0: has the original text" same_text apache apache-v2.0.md

generate mit generic -d license=MIT -d git_name="Ada Lovelace" -d copyright_year=2019
check "MIT: has the name and year" grep --line-regexp "Copyright © 2019 Ada Lovelace" "$dir/mit/LICENSE.md"
check "MIT: saves the name" grep "copyright_holder: Ada Lovelace" "$dir/mit/.copier-answers.yml"
check "MIT: only saves the confirmed name" not grep git_name "$dir/mit/.copier-answers.yml"
generate year generic -d license=MIT -d copyright_holder="Ada Lovelace"
check "MIT: suggests the current year" grep "Copyright © $(date +%Y) Ada" "$dir/year/LICENSE.md"
check "MIT: doesn't guess the name" not generate unnamed generic -d license=MIT
check "MIT: says that the name is missing" grep "copyright_holder" "$dir/error"

generate none generic -d license=none
check "no license: has no file" test ! -e "$dir/none/LICENSE.md"
check "no license: not in the README" not grep -i license "$dir/none/README.md"
check "no license: not for packages" not generate package python -d license=none -d git_name="Ada"
check "no license: says why" grep "released need one" "$dir/error"

exit "$failed"
