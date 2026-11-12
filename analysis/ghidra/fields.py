# usage: fields.py <ClassName> : fields of the class in analysis/dump.cs, marking Unity-serialized ones (S = [SerializeField] or public non-static)
import sys, re, os
dump = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'analysis', 'dump.cs')
want = sys.argv[1]
lines = open(dump, encoding='utf-8').read().split('\n')
i = 0
while i < len(lines):
    l = lines[i]
    m = re.match(r'(?:public |private |internal |protected )?(?:sealed |abstract |static )*(?:class|struct) ([\w.<>]+)', l)
    if m and (m.group(1) == want or l.split(' // ')[0].endswith(' ' + want) or (' ' + want + ' :') in l):
        print(l[:120]); j = i + 2; pend = []
        while j < len(lines) and not lines[j].startswith('\t// Properties') and not lines[j].startswith('\t// Methods') and lines[j] != '}':
            t = lines[j].strip()
            if t.startswith('['): pend.append(t)
            elif t and not t.startswith('//'):
                ser = any('SerializeField' in p for p in pend) or (t.startswith('public ') and ' const ' not in t and ' static ' not in t)
                print(('S ' if ser else '  ') + t[:110])
                pend = []
            j += 1
        break
    i += 1
