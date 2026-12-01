#!/usr/bin/env bash
# Shared set-up of the shell tests (sourced): a scratch folder, the LOG file, a `sleep` stub and `fail`; each test adds its own `az` stub and calls use_stubs.
here="$(cd "$(dirname "${BASH_SOURCE[1]}")" && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir "$work/bin" "$work/repo"
export LOG="$work/log"
: > "$LOG"

cat > "$work/bin/sleep" <<'STUB'
#!/usr/bin/env bash
echo "sleep $*" >> "$LOG"
STUB

use_stubs() {
  chmod +x "$work/bin/"*
  export PATH="$work/bin:$PATH"
}

fail() { echo "FAIL: $*" >&2; echo "--- log" >&2; cat "$LOG" >&2; exit 1; }
