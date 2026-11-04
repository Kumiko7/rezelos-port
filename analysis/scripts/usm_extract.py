"""Decrypt and demux CRI USM movies (adv_movie_*.usm etc.) to playable files.

Key: CriWareDecrypterConfig.key serialized in the APK's assets/bin/Data/level0.
Video is VP9 in IVF; audio is ADX, masked per chunk. Both are muxed into <out>/<name>.mkv with ffmpeg.

usage: usm_extract.py <out_dir> <ffmpeg> <file.usm>...
"""
import os, struct, subprocess, sys, tempfile

KEY = 1611432018519751642


def masks(key):
    c = key.to_bytes(8, 'little')
    t = [0] * 0x20
    t[0x00] = c[0]
    t[0x01] = c[1]
    t[0x02] = c[2]
    t[0x03] = (c[3] - 0x34) & 0xFF
    t[0x04] = (c[4] + 0xF9) & 0xFF
    t[0x05] = c[5] ^ 0x13
    t[0x06] = (c[6] + 0x61) & 0xFF
    t[0x07] = t[0x00] ^ 0xFF
    t[0x08] = (t[0x02] + t[0x01]) & 0xFF
    t[0x09] = (t[0x01] - t[0x07]) & 0xFF
    t[0x0A] = t[0x02] ^ 0xFF
    t[0x0B] = t[0x01] ^ 0xFF
    t[0x0C] = (t[0x0B] + t[0x09]) & 0xFF
    t[0x0D] = (t[0x08] - t[0x03]) & 0xFF
    t[0x0E] = t[0x0D] ^ 0xFF
    t[0x0F] = (t[0x0A] - t[0x0B]) & 0xFF
    t[0x10] = (t[0x08] - t[0x0F]) & 0xFF
    t[0x11] = t[0x10] ^ t[0x07]
    t[0x12] = t[0x0F] ^ 0xFF
    t[0x13] = t[0x03] ^ 0x10
    t[0x14] = (t[0x04] - 0x32) & 0xFF
    t[0x15] = (t[0x05] + 0xED) & 0xFF
    t[0x16] = t[0x06] ^ 0xF3
    t[0x17] = (t[0x13] - t[0x0F]) & 0xFF
    t[0x18] = (t[0x15] + t[0x07]) & 0xFF
    t[0x19] = (0x21 - t[0x13]) & 0xFF
    t[0x1A] = t[0x14] ^ t[0x17]
    t[0x1B] = (t[0x16] + t[0x16]) & 0xFF
    t[0x1C] = (t[0x17] + 0x44) & 0xFF
    t[0x1D] = (t[0x03] + t[0x04]) & 0xFF
    t[0x1E] = (t[0x05] - t[0x16]) & 0xFF
    t[0x1F] = t[0x1D] ^ t[0x13]
    v1 = bytes(t)
    v2 = bytes(x ^ 0xFF for x in t)
    a = bytes((b'URUC'[(i >> 1) & 3] if i & 1 else t[i] ^ 0xFF) for i in range(0x20))
    return v1, v2, a


V1, V2, AM = masks(KEY)


def unmask_video(p):
    d = bytearray(p)
    size = len(d) - 0x40
    if size >= 0x200:
        b = 0x40
        mask = bytearray(V2)
        for i in range(0x100, size):
            d[b + i] ^= mask[i & 0x1F]
            mask[i & 0x1F] = d[b + i] ^ V2[i & 0x1F]
        mask = bytearray(V1)
        for i in range(0x100):
            mask[i & 0x1F] ^= d[b + 0x100 + i]
            d[b + i] ^= mask[i & 0x1F]
    return bytes(d)


def unmask_audio(p):
    d = bytearray(p)
    for i in range(0x140, len(d)):
        d[i] ^= AM[i & 0x1F]
    return bytes(d)


def demux(path):
    d = open(path, 'rb').read()
    p, v, a = 0, bytearray(), bytearray()
    while p + 8 <= len(d):
        sig = d[p:p + 4]
        size, = struct.unpack('>I', d[p + 4:p + 8])
        off, pad = struct.unpack('>HH', d[p + 8:p + 12])
        if d[p + 15] & 3 == 0:  # data chunk (not header/seek/metadata)
            body = d[p + 8 + off:p + 8 + size - pad]
            if sig == b'@SFV':
                v += unmask_video(body)
            elif sig == b'@SFA':
                # each audio chunk is masked on its own from 0x140; the first holds the
                # plain ADX header (0x8000), which once made every chunk look unmasked
                # and turned the clips' audio into silence (fixed 2026-11-04)
                a += body if body[:2] == b'\x80\x00' else unmask_audio(body)
        p += 8 + size
    return bytes(v), bytes(a)


def main():
    out_dir, ffmpeg = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)
    for path in sys.argv[3:]:
        name = os.path.splitext(os.path.basename(path))[0]
        v, a = demux(path)
        with tempfile.TemporaryDirectory() as tmp:
            vf, af = os.path.join(tmp, 'v.ivf'), os.path.join(tmp, 'a.adx')
            open(vf, 'wb').write(v)
            cmd = [ffmpeg, '-v', 'error', '-y', '-i', vf]
            if a:
                open(af, 'wb').write(a)
                cmd += ['-i', af]
            # ADX can't be stream-copied into MKV; video is copied untouched
            cmd += ['-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', os.path.join(out_dir, name + '.mkv')]
            r = subprocess.run(cmd, capture_output=True, text=True)
            print(name, 'ok' if r.returncode == 0 else 'FAIL ' + r.stderr[:200], flush=True)


if __name__ == '__main__':
    main()
