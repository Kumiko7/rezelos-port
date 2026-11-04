"""Extract files from CRI CPK archives (advs_*.cpk voice packs).

Parses the @UTF TOC and writes each file under <out_dir>/<cpk name>/.
Only uncompressed entries are supported (FileSize == ExtractSize), which is
all the voice packs use.

usage: cpk_extract.py <out_dir> <file.cpk>...
"""
import os, struct, sys


def utf_table(d):
    assert d[:4] == b'@UTF', d[:4]
    size, rows_off, str_off, data_off, name_off, ncols, rowlen, nrows = struct.unpack('>IIIIIHHI', d[4:32])
    base = 8
    strs = d[base + str_off:base + data_off]
    cstr = lambda o: strs[o:strs.index(b'\0', o)].decode('utf-8', 'replace')
    fmt = {0: 'B', 1: 'b', 2: 'H', 3: 'h', 4: 'I', 5: 'i', 6: 'Q', 7: 'q', 8: 'f', 9: 'd'}
    cols, p = [], 32
    for _ in range(ncols):
        flags = d[p]; p += 1
        name = cstr(struct.unpack('>I', d[p:p + 4])[0]); p += 4
        storage, typ = flags & 0xF0, flags & 0x0F
        const = None
        if storage == 0x30:  # constant value stored in the schema
            const, p = read(d, p, typ, fmt, cstr, base + data_off)
        cols.append((name, storage, typ, const))
    rows = []
    for r in range(nrows):
        p = base + rows_off + r * rowlen
        row = {}
        for name, storage, typ, const in cols:
            if storage == 0x50:
                row[name], p = read(d, p, typ, fmt, cstr, base + data_off)
            else:
                row[name] = const
        rows.append(row)
    return rows


def read(d, p, typ, fmt, cstr, data_base):
    if typ in fmt:
        n = struct.calcsize(fmt[typ])
        return struct.unpack('>' + fmt[typ], d[p:p + n])[0], p + n
    if typ == 0xA:
        return cstr(struct.unpack('>I', d[p:p + 4])[0]), p + 4
    if typ == 0xB:
        o, n = struct.unpack('>II', d[p:p + 8])
        return d[data_base + o:data_base + o + n], p + 8
    raise ValueError(f'type {typ}')


def extract(path, out_dir):
    d = open(path, 'rb').read()
    hdr = utf_table(d[0x10:])[0]
    toc_off = hdr['TocOffset']
    assert d[toc_off:toc_off + 4] == b'TOC '
    entries = utf_table(d[toc_off + 0x10:])
    base = min(toc_off, hdr.get('ContentOffset') or toc_off)
    dst = os.path.join(out_dir, os.path.splitext(os.path.basename(path))[0])
    os.makedirs(dst, exist_ok=True)
    for e in entries:
        assert e['FileSize'] == e['ExtractSize'], 'compressed entry'
        off = base + e['FileOffset']
        name = e['FileName'] if not e.get('DirName') else os.path.join(e['DirName'], e['FileName'])
        open(os.path.join(dst, name), 'wb').write(d[off:off + e['FileSize']])
    return len(entries)


if __name__ == '__main__':
    for f in sys.argv[2:]:
        print(os.path.basename(f), extract(f, sys.argv[1]))
