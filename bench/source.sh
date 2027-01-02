#!/bin/bash
set -euo pipefail
export LC_ALL=C
mkdir -p "$1/test"
cp zlib/*.[ch] bench/{Makefile,run.sh} "$1"
cp zlib/test/{example,minigzip}.c "$1/test/"
(cd "$1"; for i in {1..12}; do cat *.[ch]; done >input)
test "$(wc -c < "$1/input" | tr -d ' ')" = 13073640
