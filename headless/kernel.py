"""Read the Ubuntu package's arm64 Linux Image, including EFI zboot containers."""
from pathlib import Path
import struct
import sys
import zlib
from compression import zstd


def image(data):
    if data[4:8] == b"zimg":
        offset, size = struct.unpack_from("<II", data, 8)
        compression = data[24:56].split(b"\0")[0]
        if offset < 64 or not size or offset + size > len(data):
            raise ValueError("invalid zboot extent")
        payload = data[offset:offset + size]
        if compression == b"gzip":
            decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
        elif compression == b"zstd":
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
