#!/bin/sh
set -eu
export LC_ALL=C
echo BENCH:BUILD
make -s -j4 all
echo BENCH:TEST
./example >result.txt
grep -q 'large_inflate(): OK' result.txt
echo BENCH:PACK
./minigzip <input >packed.gz
./minigzip -d <packed.gz >unpacked
cmp input unpacked
echo BENCH:PASS
