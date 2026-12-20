#!/bin/bash
# skim smoke test - run with: smoke_test.sh <path-to-sk-binary>
# Uses non-interactive --filter mode (no TTY required)
SK="$1"
[ -x "$SK" ] || { echo "SMOKE_TOTAL=1 FAIL (binary missing)"; exit 1; }
"$SK" --version > /dev/null 2>&1 || { echo "SMOKE_TOTAL=1 FAIL (--version exited non-zero)"; exit 1; }

OUT=$(printf 'apple\nbanana\ncherry\napricot\n' | LIBPATH="${ZOSLIB_HOME:-/home/haritha/zopen_23may/zopen/usr/local/zopen/zoslib/lib}:${LIBPATH}" "$SK" --filter 'ap' 2>/dev/null)
EXPECTED=$(printf 'apple\napricot')
if [ "$OUT" = "$EXPECTED" ]; then
  echo "SMOKE_TOTAL=1 ok"
  exit 0
else
  echo "SMOKE_TOTAL=1 FAIL (filter mismatch: got '$OUT')"
  exit 1
fi
