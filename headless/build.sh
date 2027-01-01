#!/usr/bin/env bash
# Disposable Ubuntu arm64 builder, no mounting or physical devices.
set -euo pipefail
export LC_ALL=C
test "$(uname -m)" = aarch64
mkdir candidate staging
base=$PWD
cd staging
pkg=$(apt-cache depends linux-image-generic | awk '/Depends: linux-image-[0-9].*-generic$/ && !p {print $2;p=1}')
version=${pkg#linux-image-}
[[ $version =~ ^[0-9.]+-[0-9]+-generic$ ]]
apt-get download "$pkg" "linux-modules-$version" busybox-static
sha256sum ./*.deb > ../candidate/packages.sha256
for deb in *.deb; do dpkg-deb -x "$deb" sysroot; done
kernel="sysroot/boot/vmlinuz-$version"
if gzip -t "$kernel" 2>/dev/null; then gzip -dc "$kernel" > ../candidate/Image; else cp "$kernel" ../candidate/Image; fi
mkdir -p initrd/{bin,dev,proc,sys,newroot,modules} root/{bin,sbin,dev,proc,sys}
bb=$(find sysroot -type f -name busybox -print -quit)
for dir in initrd root; do cp "$bb" "$dir/bin/busybox"; done
install -m755 ../headless/init initrd/init
install -m755 ../headless/guest root/sbin/init
printf '%s\n' "$GITHUB_SHA" > root/generation
# Ubuntu uses merged /usr. Expose the package tree to kmod without touching the host.
if [[ ! -d sysroot/lib ]]; then ln -s usr/lib sysroot/lib; fi
depmod -b "$PWD/sysroot" "$version"
modprobe -d "$PWD/sysroot" -S "$version" --show-depends virtio_pci > modules
for module in virtio_blk ext4; do
    modprobe -d "$PWD/sysroot" -S "$version" --show-depends "$module" >> modules
done
i=0
while read -r path; do
    i=$((i+1))
    dest=$(printf "initrd/modules/%03d.ko" "$i")
    case "$path" in
        *.zst) zstd -dc "$path" > "$dest";;
        *.xz) xz -dc "$path" > "$dest";;
        *.ko) cp "$path" "$dest";;
        *) exit 1;;
    esac
done < <(awk '$1=="insmod" && !seen[$2]++ {print $2}' modules)
(cd initrd && find . -print0 | sort -z | cpio --null -o -H newc --owner=0:0 | gzip -n > ../../candidate/initrd.gz)
for profile in missing fixed; do
    if [[ $profile = fixed ]]; then
        gcc -O2 -static -Wall -Wextra -Werror "$base/headless/workload.c" -o root/workload
        test "$(root/workload)" = 78498
    fi
    truncate -s 32M "../candidate/$profile.raw"
    mkfs.ext4 -q -F -d root -E lazy_itable_init=0,lazy_journal_init=0 "../candidate/$profile.raw"
done
file ../candidate/Image
