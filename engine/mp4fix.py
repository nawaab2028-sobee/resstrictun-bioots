"""
Removes a picture that was stored INSIDE an MP4 / MOV file.

Some uploaders "apply a thumbnail" by adding the picture to the file as a one-frame video
track. When that track comes first, players show the picture full screen and only the sound
plays. The track (and, on request, the cover-art tag) is switched off by renaming its box to
"free", which players skip. Nothing is re-encoded or moved, so it takes milliseconds even
for a 2 GB file.
"""
import os
import struct

MAX_MOOV = 64 * 1024 * 1024


def _boxes(data, start, end):
    """(type, box start, payload start, box end) of every box in data[start:end]."""
    while start + 8 <= end:
        size, kind = struct.unpack_from(">I4s", data, start)
        header = 8
        if size == 1 and start + 16 <= end:
            size, header = struct.unpack_from(">Q", data, start + 8)[0], 16
        elif size == 0:
            size = end - start
        if size < header or start + size > end:
            return
        yield kind, start, start + header, start + size
        start += size


def _find(data, start, end, *path):
    for kind, box, payload, stop in _boxes(data, start, end):
        if kind == path[0]:
            return (box, payload, stop) if len(path) == 1 else _find(data, payload, stop, *path[1:])
    return None


def _read_moov(f, file_size):
    position = 0
    while position + 8 <= file_size:
        f.seek(position)
        head = f.read(16)
        size, kind = struct.unpack_from(">I4s", head)
        header = 8
        if size == 1 and len(head) == 16:
            size, header = struct.unpack_from(">Q", head, 8)[0], 16
        elif size == 0:
            size = file_size - position
        if size < header or position + size > file_size:
            return None
        if kind == b"moov":
            if size > MAX_MOOV:
                return None
            f.seek(position)
            return position, header, bytearray(f.read(size))
        position += size
    return None


def _track(data, payload, stop):
    hdlr = _find(data, payload, stop, b"mdia", b"hdlr")
    stbl = _find(data, payload, stop, b"mdia", b"minf", b"stbl")
    if not hdlr or not stbl:
        return None
    handler = bytes(data[hdlr[1] + 8:hdlr[1] + 12])
    codec, samples = "?", 0
    stsd = _find(data, stbl[1], stbl[2], b"stsd")
    if stsd and stsd[1] + 16 <= stsd[2]:
        codec = bytes(data[stsd[1] + 12:stsd[1] + 16]).decode("latin-1").strip()
    sizes = _find(data, stbl[1], stbl[2], b"stsz") or _find(data, stbl[1], stbl[2], b"stz2")
    if sizes and sizes[1] + 12 <= sizes[2]:
        samples = struct.unpack_from(">I", data, sizes[1] + 8)[0]
    return handler, codec, samples


def clean(path, remove_cover_art=False):
    """
    Returns (changed, description of the tracks), or None if this is not an MP4 / MOV file.
    Must only be used on our own downloaded copy: it edits the file in place.
    """
    file_size = os.path.getsize(path)
    with open(path, "r+b") as f:
        if f.read(12)[4:8] not in (b"ftyp", b"moov", b"wide", b"mdat"):
            return None
        found = _read_moov(f, file_size)
        if not found:
            return None
        position, header, moov = found

        tracks = []
        for kind, box, payload, stop in _boxes(moov, header, len(moov)):
            if kind == b"trak":
                info = _track(moov, payload, stop)
                if info:
                    tracks.append((box, payload, stop, *info))
        description = ", ".join(f"{t[3].decode('latin-1')}:{t[4]}:{t[5]}" for t in tracks)

        videos = [t for t in tracks if t[3] == b"vide"]
        main = max(videos, key=lambda t: t[5], default=None)
        changed = []
        # a real video has many frames; a picture stored as a track has one
        if main and main[5] > 30:
            for box, *_, samples in videos:
                if samples <= 2:
                    moov[box + 4:box + 8] = b"free"
                    changed.append("picture track")
            if changed:  # the real video may be marked "disabled" next to the picture
                tkhd = _find(moov, main[1], main[2], b"tkhd")
                if tkhd:
                    moov[tkhd[1] + 3] |= 0x03  # enabled + used in the movie

        if remove_cover_art:
            meta = _find(moov, header, len(moov), b"udta", b"meta")
            if meta:
                # MP4 "meta" starts with 4 version bytes, QuickTime's does not
                start = meta[1] if bytes(moov[meta[1] + 4:meta[1] + 8]) == b"hdlr" else meta[1] + 4
                covr = _find(moov, start, meta[2], b"ilst", b"covr")
                if covr:
                    moov[covr[0] + 4:covr[0] + 8] = b"free"
                    changed.append("cover art")

        if changed:
            f.seek(position)
            f.write(moov)  # same length: no other offset in the file moves
    return changed, description
