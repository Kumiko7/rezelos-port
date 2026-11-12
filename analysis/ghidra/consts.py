# usage: consts.py <class-file-substring> : float constants (hex immediates) seen near timing-ish calls, per function (decompile output)
import re, struct, glob, sys, os
d = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'analysis', 'decomp')
for f in sorted(glob.glob(os.path.join(d, '*%s*.c' % sys.argv[1]))):
    cur = None; out = {}
    for l in open(f, encoding='utf-8').read().split('\n'):
        m = re.match(r'// ==== RVA (0x[0-9a-f]+)\s+\S+?\$\$(.*)', l)
        if m: cur = m.group(1) + ' ' + m.group(2)[:30]; continue
        if not re.search(r'Time|Delay|Wait|Seconds|DOTween|Lerp|Speed|Smooth|Animator|Duration|Fade|Alpha', l): continue
        for h in re.findall(r'\b0x([34][0-9a-f]{7})\b', l):
            v = struct.unpack('<f', struct.pack('<I', int(h, 16)))[0]
            if 1e-3 < abs(v) < 1e4: out.setdefault(cur, set()).add('%g' % v)
    for k, v in out.items(): print(os.path.basename(f)[14:-2], k, sorted(v))
