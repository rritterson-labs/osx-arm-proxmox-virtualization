"""Read the Ubuntu package's arm64 Linux Image, including EFI zboot containers."""
from pathlib import Path
import struct
import sys
import zlib


def linux_section(data):
    if len(data) < 64:
        raise ValueError("short PE header")
    pe, = struct.unpack_from("<I", data, 60)
    if pe + 24 > len(data) or data[pe:pe+6] != b"PE\0\0d\xaa":
        raise ValueError("expected ARM64 PE")
    count, = struct.unpack_from("<H", data, pe+6)
    size, = struct.unpack_from("<H", data, pe+20)
    table = pe + 24 + size
    if not 0 < count <= 96 or table + 40 * count > len(data):
        raise ValueError("invalid section table")
    kernels = []
    for i in range(count):
        name, length, _, raw, start = struct.unpack_from("<8sIIII", data, table + 40*i)
        if name.rstrip(b"\0") == b".linux":
            if not 0 < length <= raw or start < table + count*40 or start + raw > len(data):
                raise ValueError("invalid kernel section")
            kernels.append((start, length))
    if len(kernels) != 1:
        raise ValueError("expected one kernel")
    start, length = kernels[0]
    return data[start:start+length]


def image(data):
    if data.startswith(b"MZ") and data[4:8] != b"zimg" and data[56:60] != b"ARMd":
        data = linux_section(data)
    if data[4:8] == b"zimg":
        offset, size = struct.unpack_from("<II", data, 8)
        compression = data[24:56].split(b"\0")[0]
        if offset < 64 or not size or offset + size > len(data):
            raise ValueError("invalid zboot extent")
        payload = data[offset:offset + size]
        if compression == b"gzip":
            decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
        elif compression == b"zstd":
            from compression import zstd
            decoder = zstd.ZstdDecompressor()
        else:
            raise ValueError("unknown compression")
        data = decoder.decompress(payload, 128 << 20)
        if not decoder.eof:
            raise ValueError("truncated or oversized kernel")
    if data[56:60] != b"ARM\x64":
        raise ValueError("expected Linux arm64 Image")
    return data


if __name__ == "__main__":
    Path(sys.argv[2]).write_bytes(image(Path(sys.argv[1]).read_bytes()))
