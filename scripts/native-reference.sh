#!/usr/bin/env bash
# Exercise independent reference tests even if another comparison fails.
set -euo pipefail
test "$(uname -m)" = arm64
test "$(git -C pectin rev-parse HEAD)" = 16b66d3cb0c54562de380cceac16e0426f2d0c6f
base=$PWD
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd pectin
s=kernel/translation
t=tests/cpu
cc=(xcrun clang -std=c11 -O2 -Wall -Wextra -Werror)
xcrun clang --version
sysctl -n machdep.cpu.brand_string
"${cc[@]}" -O1 -fsanitize=address,undefined -I"$s" -Ikernel/shim "$t/platform.c" -o "$work/platform"
"${cc[@]}" -Wno-format -I"$s" "$t/arithmetic.c" -o "$work/original"
"${cc[@]}" -Wno-format -I"$s" "$t/x86_float.c" "$s/x86_float.S" -o "$work/x86_float"
"${cc[@]}" -I"$s" "$t/complex_float.c" "$s/complex_float.S" -o "$work/complex_float"
"${cc[@]}" -I"$s" "$t/rosetta_hook.c" tools/rosetta/hook.c "$s/x86_float.S" -o "$work/rosetta_hook"
mkdir -p "$work/$s"
cp "$s/rounding.h" "$work/$s"
(cd "$work" && git apply "$base/experiments/fjcvtzs.patch")
"${cc[@]}" -Wno-format -I"$work/$s" -I"$s" "$t/arithmetic.c" -o "$work/candidate"
result=0
for item in platform original candidate complex_float x86_float rosetta_hook; do
    echo "== $item =="
    status=0
    "$work/$item" >"$work/out" || status=$?
    cat "$work/out"
    if [[ $item == original && $status == 1 ]] && grep -Eq '^1e7e0000\(000801a59e842fb5 .* 0 40000000 80, emulated .* 0 0 80$' "$work/out"; then
        echo '::warning::Pinned FJCVTZS mismatch reproduced. Candidate checked separately.'
    elif [[ $item == x86_float && $status == 0 ]] && grep -q '^SKIP x86 floating point: this Mac has no FEAT_AFP' "$work/out"; then
        echo '::warning::Alternate floating point hardware unavailable.'
    elif [[ $status != 0 ]] || ! grep -q '^PASS ' "$work/out"; then
        result=1
    fi
done
exit "$result"
