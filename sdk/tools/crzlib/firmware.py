"""Read TI K3 boot images: FIT sub-images and the X.509 boot certificate."""

import hashlib
import struct

from .common import require

BOOT_INFO_OID = "1.3.6.1.4.1.294.1.9"


def fdt_nodes(blob):
    magic, total, off_struct, off_strings = struct.unpack_from(">4I", blob)
    size_strings, = struct.unpack_from(">I", blob, 32)
    require(magic == 0xD00DFEED, "FIT 이미지가 아닙니다.")
    strings = blob[off_strings:off_strings + size_strings]
    pos, path, nodes = off_struct, [], {}
    while True:
        token, = struct.unpack_from(">I", blob, pos)
        pos += 4
        if token == 1:
            end = blob.index(b"\0", pos)
            path.append(blob[pos:end].decode())
            pos = (end + 4) & ~3
            nodes["/".join(path)] = {}
        elif token == 3:
            length, name_off = struct.unpack_from(">II", blob, pos)
            pos += 8
            name = strings[name_off:strings.index(b"\0", name_off)].decode()
            nodes["/".join(path)][name] = blob[pos:pos + length]
            pos = (pos + length + 3) & ~3
        elif token == 2:
            path.pop()
        elif token == 9:
            return nodes, (total + 3) & ~3


def fit_images(blob):
    """Return {name: data} for /images/* of a FIT with internal or external data."""
    nodes, total = fdt_nodes(blob)
    images = {}
    for key, props in nodes.items():
        parts = key.split("/")
        if len(parts) == 3 and parts[1] == "images":
            if "data" in props:
                images[parts[2]] = props["data"]
            else:
                size, = struct.unpack(">I", props["data-size"])
                if "data-position" in props:
                    start, = struct.unpack(">I", props["data-position"])
                else:
                    start = total + struct.unpack(">I", props["data-offset"])[0]
                images[parts[2]] = blob[start:start + size]
    return images


def _length(blob, pos):
    first = blob[pos]
    if first < 0x80:
        return first, pos + 1
    count = first & 0x7F
    return int.from_bytes(blob[pos + 1:pos + 1 + count], "big"), pos + 1 + count


def split_cert(data):
    """Split a leading DER certificate (TI x509 wrapper) from its payload."""
    if data[:1] != b"\x30":
        return b"", data
    length, pos = _length(data, 1)
    return data[:pos + length], data[pos + length:]


def _walk(blob, depth, out):
    pos = 0
    while pos < len(blob):
        tag = blob[pos]
        length, start = _length(blob, pos + 1)
        value = blob[start:start + length]
        out.append((depth, tag, value))
        if tag & 0x20:
            _walk(value, depth + 1, out)
        elif tag == 0x04 and value[:1] == b"\x30":
            try:
                _walk(value, depth + 1, out)
            except (IndexError, ValueError):
                pass
        pos = start + length
    return out


def _oid(value):
    parts, number = [value[0] // 40, value[0] % 40], 0
    for byte in value[1:]:
        number = (number << 7) | (byte & 0x7F)
        if not byte & 0x80:
            parts.append(number)
            number = 0
    return ".".join(map(str, parts))


def boot_components(blob):
    """Return [(type, data)] of a combined tiboot3 image, each checked against its SHA-512."""
    cert, payload = split_cert(blob)
    items = _walk(cert, 0, [])
    starts = [i for i, (_, tag, value) in enumerate(items) if tag == 6 and _oid(value) == BOOT_INFO_OID]
    require(len(starts) == 1, "tiboot3 인증서에 부트 구성 정보가 없습니다.")
    fields = [(tag, value) for depth, tag, value in items[starts[0] + 1:] if depth == 8]
    result, offset = [], 0
    for i in range(0, len(fields) - 6, 7):
        kind, size, digest = fields[i][1], fields[i + 4][1], fields[i + 6][1]
        data = payload[offset:offset + int.from_bytes(size, "big")]
        offset += len(data)
        require(hashlib.sha512(data).digest() == digest, "tiboot3 구성 요소의 SHA-512가 맞지 않습니다.")
        result.append((int.from_bytes(kind, "big"), data))
    require(offset == len(payload), "tiboot3 구성 요소 크기가 맞지 않습니다.")
    return result
