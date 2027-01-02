#!/bin/bash
# Assemble a disposable guest from an ARM Ubuntu or Debian compiler installation.
set -euo pipefail
export LC_ALL=C PATH="/usr/sbin:$PATH"
test "$(uname -m)" = aarch64
base=$PWD
root=$base/bench-root
mkdir "$root"
mkdir -p "$root"/{dev,proc,sys,tmp,bin,sbin,usr/bin}
ln -s usr/lib "$root/lib"
install -m755 bench/init "$root/sbin/init"
debugfs -R "dump /bin/busybox $root/bin/busybox" candidate/fixed.raw
chmod 755 "$root/bin/busybox"
bash bench/source.sh "$root/src"
tools=$(dirname "$(gcc -print-prog-name=cc1)")
libgcc=$(dirname "$(gcc -print-libgcc-file-name)")
libs=/usr/lib/aarch64-linux-gnu
programs=(/usr/bin/{gcc,as,ld,ar,make} "$tools"/{cc1,collect2})
cp -L --parents "${programs[@]}" "$libgcc"/{crtbeginT.o,crtend.o,libgcc.a,libgcc_eh.a} \
    "$libs"/{crt1.o,crti.o,crtn.o,libc.a} "$root/"
# Copy just the compiler runtime dependencies and the headers used by this source.
ldd "${programs[@]}" | awk '/=> \// {print $3} /^\s*\/.*ld-linux/ {print $1}' | sort -u >libraries
echo /lib/ld-linux-aarch64.so.1 >>libraries
while read -r lib; do
    dest=${lib/#\/lib\//\/usr\/lib\/}
    install -D -m755 "$lib" "$root$dest"
done <libraries
(cd "$root/src"; gcc -fno-canonical-system-headers -O2 -I. -DZ_HAVE_UNISTD_H -M *.c test/*.c) | tr ' ' '\n' | grep '^/' | sort -u >headers
xargs -r cp -L --parents -t "$root" <headers
gcc -dumpfullversion
echo "9473bcb46555318ddeea6cf9abc3ee4ec1e5cf503f7589b94765d9f24c64c8f9  bench-root/src/input" | sha256sum -c -
truncate -s 256M bench.raw
mkfs.ext4 -q -F -d "$root" -E lazy_itable_init=0,lazy_journal_init=0 bench.raw
