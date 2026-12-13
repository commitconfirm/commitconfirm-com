"""Media helpers: reading image sizes and removing JPEG metadata.

Standard library only. Nothing here changes pixels.
"""
import re

VARIANT_RE = re.compile(r"-(\d+)x(\d+)(\.[A-Za-z0-9]+)$")


def original_name(path):
    """`a/b-300x200.png` -> `a/b.png`; a path with no size suffix is returned as is."""
    return VARIANT_RE.sub(r"\3", path)


def variant_size(path):
    m = VARIANT_RE.search(path)
    return (int(m.group(1)), int(m.group(2))) if m else None


def image_size(data):
    """(width, height) of a PNG, GIF or JPEG, or None if not recognised."""
    if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little")
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 4 <= len(data):
            if data[i] != 0xFF:
                return None
            marker = data[i + 1]
            if marker == 0xFF:
                i += 1
                continue
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            length = int.from_bytes(data[i + 2:i + 4], "big")
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                return (int.from_bytes(data[i + 7:i + 9], "big"),
                        int.from_bytes(data[i + 5:i + 7], "big"))
            i += 2 + length
    return None


def withheld_hashes(uploads, originals):
    """SHA-256 of every file in the export that is one of `originals` (paths
    under uploads/) or any size variant of one, inventoried or not."""
    import hashlib
    import os
    hashes = {}
    for original in originals:
        folder = os.path.join(uploads, os.path.dirname(original))
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            rel = os.path.dirname(original) + "/" + name
            if original_name(rel) == original:
                with open(os.path.join(folder, name), "rb") as handle:
                    hashes[hashlib.sha256(handle.read()).hexdigest()] = rel
    return hashes


def find_withheld(tree, hashes):
    """Files anywhere under `tree` whose bytes are one of the withheld files.
    Returns [(path relative to tree, export path it is a copy of)]."""
    import hashlib
    import os
    found = []
    for root, _, names in os.walk(tree):
        for name in sorted(names):
            path = os.path.join(root, name)
            with open(path, "rb") as handle:
                digest = hashlib.sha256(handle.read()).hexdigest()
            if digest in hashes:
                found.append((os.path.relpath(path, tree).replace(os.sep, "/"), hashes[digest]))
    return sorted(found)


def strip_jpeg_metadata(data):
    """Return the JPEG without its metadata segments.

    Drops EXIF/XMP (APP1), IPTC/Photoshop (APP13), comments and the other
    application segments. Keeps JFIF (APP0), ICC colour profiles (APP2) and
    the Adobe segment (APP14), which decoders need to show the same colours.
    The compressed image data is copied byte for byte.
    """
    if data[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG")
    out = bytearray(b"\xff\xd8")
    i = 2
    while i < len(data):
        if data[i] != 0xFF:
            raise ValueError("bad JPEG segment at byte %d" % i)
        marker = data[i + 1]
        if marker == 0xFF:
            i += 1
            continue
        if marker == 0xDA:                       # start of scan: image data follows
            out += data[i:]
            break
        if marker == 0x01 or 0xD0 <= marker <= 0xD9:
            out += data[i:i + 2]
            i += 2
            continue
        length = int.from_bytes(data[i + 2:i + 4], "big")
        segment = data[i:i + 2 + length]
        keep = True
        if marker == 0xFE:
            keep = False
        elif marker == 0xE2:
            keep = segment[4:].startswith(b"ICC_PROFILE\x00")
        elif 0xE1 <= marker <= 0xEF and marker != 0xEE:
            keep = False
        if keep:
            out += segment
        i += 2 + length
    return bytes(out)
