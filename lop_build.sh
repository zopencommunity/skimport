#!/bin/bash
# skimport LoP build iteration: package local tree, push, build, report
set -e
PORT_DIR="$(cd "$(dirname "$0")" && pwd)"
. "${PORT_DIR}/zopen-lop-lib"

cd "${PORT_DIR}/skim"
GTAR="/home/haritha/zopen_23may/zopen/usr/local/altbin/tar"
TARBALL="/tmp/skim_src_$$.tar"
"${GTAR}" cf "${TARBALL}" --exclude=.git --exclude=target .
${LOP_SSH} "${LOP_HOST}" "rm -rf ${LOP_WORK_DIR} && mkdir -p ${LOP_WORK_DIR}"
lop_put_file "${TARBALL}" "${LOP_WORK_DIR}/src.tar"
rm -f "${TARBALL}"

${LOP_SSH} "${LOP_HOST}" \
  WORK_DIR="${LOP_WORK_DIR}" \
  RUSTC_BIN="${LOP_RUSTC}" \
  CARGO_BIN="${LOP_CARGO}" \
  bash <<'EOF'
set -e
cd "$WORK_DIR"
mkdir -p src && tar xf src.tar -C src
cd src
export RUSTC="$RUSTC_BIN"
# Cargo.lock pins newer crates than rustc 1.86 supports; re-resolve
"$CARGO_BIN" update -p time --precise 0.3.36 2>/dev/null || true
echo "=== cargo build (attempt) ==="
"$CARGO_BIN" build --release --target s390x-ibm-zos --ignore-rust-version > /tmp/skim_cargo.log 2>&1 || true
grep -cE "^error" /tmp/skim_cargo.log || true
grep -E "^error" -A6 /tmp/skim_cargo.log | head -250
exit 1
EOF
