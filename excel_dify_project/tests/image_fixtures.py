import struct
import zlib


def png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return len(data).to_bytes(4, "big") + chunk_type + data + crc.to_bytes(4, "big")


def png_screenshot(
    width: int = 1280,
    height: int = 720,
    *,
    metadata_text: str = "",
    compressed_metadata_text: str = "",
) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    row = b"\x00" + (b"\xf1\xf5\xfb" * width)
    raw_pixels = row * height
    chunks = [
        png_chunk(b"IHDR", ihdr),
    ]
    if metadata_text:
        chunks.append(png_chunk(b"tEXt", b"Comment\x00" + metadata_text.encode("ascii")))
    if compressed_metadata_text:
        compressed_text = zlib.compress(compressed_metadata_text.encode("utf-8"))
        chunks.append(png_chunk(b"iTXt", b"Comment\x00\x01\x00\x00\x00" + compressed_text))
    chunks.extend(
        [
            png_chunk(b"IDAT", zlib.compress(raw_pixels, level=1)),
            png_chunk(b"IEND", b""),
        ]
    )
    return b"\x89PNG\r\n\x1a\n" + b"".join(chunks)
