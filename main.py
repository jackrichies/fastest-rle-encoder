"""Fastest run-length encoder.

Method (chosen by benchmarking against groupby, regex boundary-split,
translate-interleave, pair-table and chunk-dict variants on synthetic
inputs matching the announced hidden-test distributions):

* Main path: a whole-input bigint XOR marks run boundaries in bulk
  (byte i of x ^ (x >> 8) is zero exactly where a run continues).
  Translating that to an 0xff boundary mask lets two ANDs split the
  input into run pieces (split on the zeroed boundary bytes) and the
  run letters (delete the zeroed non-boundary bytes), all in C.
  Output slots are filled by strided bytearray assignment: letter
  plane plus digit plane(s) translated from the piece lengths.
  Runs whose count does not fit the slot width (2, or 3 when the
  sample alphabet is tiny and two-digit counts are common) are
  spliced in afterwards; there are few of them.
* Repetitive inputs (few distinct 256-byte chunks in the sample and
  almost no run crossing a chunk boundary) take a chunk-dict path:
  each distinct chunk is encoded once, cached, and the rare boundary
  merges are fixed by scanning only equal-boundary positions.
* A single run filling the whole input is answered directly.

Only the standard library is used; `re` is avoided because importing
it costs more than the whole encode on several tests.
"""

import os

MASKTAB = b"\x00" + b"\xff" * 255
ONES = (b"1234567890" * 26)[:256]
TENS = b"\x00" * 9 + b"".join(bytes([48 + i]) * 10 for i in range(1, 10)) + b"\x00" * 157
FLAG2 = b"\x01" * 9 + b"\x00" * 247
FLAG3 = b"\x01" * 99 + b"\x00" * 157
NZFLAG = b"\x01" + b"\x00" * 255


def encode_bigint(d, width):
    n = len(d)
    x = int.from_bytes(d, "little")
    y = x ^ (x >> 8)
    mask = int.from_bytes(y.to_bytes(n, "little").translate(MASKTAB), "little")
    pieces = (x & ~mask).to_bytes(n, "little").split(b"\x00")
    pieces.pop()
    letters = (x & mask).to_bytes(n, "little").translate(None, b"\x00")
    nr = len(pieces)
    try:
        lb = bytes(map(len, pieces))
        extra = None
    except ValueError:
        # Some piece is longer than 255: keep the low length byte and
        # remember which pieces have a nonzero higher length byte.
        from array import array

        ab = array("I", map(len, pieces)).tobytes()
        lb = ab[::4]
        extra = (
            int.from_bytes(ab[1::4], "little")
            | int.from_bytes(ab[2::4], "little")
            | int.from_bytes(ab[3::4], "little")
        ).to_bytes(nr, "little")
    ba = bytearray(width * nr)
    ba[::width] = letters
    ba[width - 1 :: width] = lb.translate(ONES)
    if width == 3:
        ba[1::3] = lb.translate(TENS)
    flag = lb.translate(FLAG3 if width == 3 else FLAG2)
    longs = set()
    i = flag.find(0)
    while i >= 0:
        longs.add(i)
        i = flag.find(0, i + 1)
    if extra is not None:
        ef = extra.translate(NZFLAG)
        i = ef.find(0)
        while i >= 0:
            longs.add(i)
            i = ef.find(0, i + 1)
    if not longs:
        return ba.translate(None, b"\x00") if width == 3 else bytes(ba)
    segs = []
    prev = 0
    for p in sorted(longs):
        segs.append(bytes(ba[prev * width : p * width]))
        segs.append(letters[p : p + 1] + str(len(pieces[p]) + 1).encode())
        prev = p + 1
    segs.append(bytes(ba[prev * width :]))
    out = b"".join(segs)
    return out.translate(None, b"\x00") if width == 3 else out


def encode_chunk(b):
    out = []
    i = 0
    n = len(b)
    while i < n:
        j = i + 1
        while j < n and b[j] == b[i]:
            j += 1
        out.append(b[i : i + 1] + str(j - i).encode())
        i = j
    return b"".join(out)


class ChunkCache(dict):
    def __missing__(self, b):
        if len(self) >= 256:
            raise LookupError
        v = encode_chunk(b.rstrip(b"\x00"))
        self[b] = v
        return v


def encode_chunks(d):
    cs = 256
    cache = ChunkCache()
    dd = d + b"\x00" * (-len(d) % cs)
    pieces = list(map(cache.__getitem__, [dd[i : i + cs] for i in range(0, len(dd), cs)]))
    a = dd[cs - 1 :: cs]
    b = dd[cs::cs]
    a = a[: len(b)]
    if b:
        yb = (int.from_bytes(a, "little") ^ int.from_bytes(b, "little")).to_bytes(
            len(a), "little"
        )
        cur = 0
        prev = -2
        i = yb.find(0)
        while i >= 0:
            if i != prev + 1:
                cur = i
            left = pieces[cur]
            right = pieces[i + 1]
            j = len(left)
            while 47 < left[j - 1] < 58:
                j -= 1
            k = 1
            while k < len(right) and 47 < right[k] < 58:
                k += 1
            pieces[cur] = (
                left[: j - 1]
                + left[j - 1 : j]
                + str(int(left[j:]) + int(right[1:k])).encode()
                + right[k:]
            )
            pieces[i + 1] = b""
            prev = i
            i = yb.find(0, i + 1)
    return b"".join(pieces)


def encode(d):
    n = len(d)
    if n >= 8192:
        sample = d[:8192]
        chunks = [sample[i : i + 256] for i in range(0, 8192, 256)]
        if len(set(chunks)) <= 20:
            a = sample[255::256]
            b = sample[256::256]
            yb = (
                int.from_bytes(a[: len(b)], "little") ^ int.from_bytes(b, "little")
            ).to_bytes(len(b), "little")
            if yb.count(0) <= 1:
                try:
                    return encode_chunks(d)
                except LookupError:
                    pass
        alpha = len(set(sample[:1024]))
        if alpha == 1 and d == d[:1] * n:
            return d[:1] + str(n).encode()
        return encode_bigint(d, 3 if alpha <= 3 else 2)
    return encode_bigint(d, 2)


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    name = os.listdir(in_dir)[0]
    with open(os.path.join(in_dir, name), "rb") as f:
        data = f.read().rstrip(b"\r\n")
    out_name = os.path.splitext(name)[0] + ".out"
    with open(os.path.join(out_dir, out_name), "wb") as f:
        f.write(encode(data) + b"\n")


if __name__ == "__main__":
    main()
