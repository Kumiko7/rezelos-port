# usage: show.py <class-file-substring> <method-substring> [maxlines]  -- prints decompiled functions with IL2CPP noise removed
import sys, os, re, glob
d = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'analysis', 'decomp')
cf, mm = sys.argv[1], sys.argv[2]
mx = int(sys.argv[3]) if len(sys.argv) > 3 else 120
key = len(sys.argv) > 4 and sys.argv[4] == 'k'
kre = re.compile(r'(Stella|UnityEngine|System|SGNFW|Cri|TMPro|DG|Live2D|HttpRequest)[A-Za-z0-9]*_\w+\(|"|_MM_|\(float\)|[0-9]\.[0-9]+|0x[0-9a-f]{8}|while|switch')
skipre = re.compile(r'Object_op_(In)?[Ee]quality|Object_op_Implicit|String_IsNullOrEmpty|Object_ctor|Action_ctor|Exception_ctor|NullReference|ArgumentException|StartCoroutine|MonoBehaviour|Object_op_')
noise = re.compile(r'func_0x00d418c8|TypeInfo \+ 0x12f|TypeInfo \+ 0xe0|^\s*$|^\s*\}\s*$|WARNING: Globals|bRam0000|func_0x00d4181c|^\s*(u?int|long|ulong|undefined\d*|char|bool|float|code|byte|double)\s+\**\w+(\s*\[\d+\])?;$')
import json
_d = json.load(open(os.path.join(d, '..', 'script.json'), encoding='utf-8'))
_m = {x['Address']: x['Value'] for x in _d['ScriptString']}
def _sub(m):
    v = _m.get(int(m.group(1), 16))
    return json.dumps(v, ensure_ascii=False) if v is not None else m.group(0)
SC = {0x10:'uniq_id',0x18:'scenario_id',0x20:'scenario_type',0x28:'battle_stage_id',0x30:'is_root',0x38:'position',0x40:'bg_picture',0x48:'bg_music',0x50:'se',0x58:'character',0x60:'character_image',0x68:'motion',0x70:'voice',0x78:'video',0x80:'talk_chara',0x88:'msg_text',0x90:'msg_character',0x98:'command',0xa0:'branch_list'}
anno = len(sys.argv) > 5 and sys.argv[5] == 'S'
def _an(l):
    return re.sub(r'\+ (0x[0-9a-f]+)\)', lambda m: '+ %s/*%s*/)' % (m.group(1), SC[int(m.group(1), 16)]) if int(m.group(1), 16) in SC else m.group(0), l)
import struct
def _fl(l):
    def r(m):
        try:
            v = struct.unpack('<f', struct.pack('<I', int(m.group(1), 16)))[0]
        except Exception:
            return m.group(0)
        if 1e-4 < abs(v) < 1e6: return '%s/*%.6gf*/' % (m.group(0), v)
        return m.group(0)
    def r2(m):
        h = m.group(1)
        a = struct.unpack('<f', struct.pack('<I', int(h[8:], 16)))[0]; b = struct.unpack('<f', struct.pack('<I', int(h[:8], 16)))[0]
        return '%s/*lo=%.6gf hi=%.6gf*/' % (m.group(0), a, b)
    l = re.sub(r'0x([0-9a-f]{16})', r2, l)
    return re.sub(r'0x([34bc][0-9a-f]{7})', r, l)
n = 0
for f in sorted(glob.glob(os.path.join(d, '*.c'))):
    if cf not in os.path.basename(f): continue
    txt = open(f, encoding='utf-8').read()
    parts = re.split(r'\n(?=// ==== RVA)', txt)
    for p in parts:
        h = p.split('\n', 1)[0]
        if mm in h:
            print('#####', os.path.basename(f), h)
            c = 0
            for l in p.split('\n')[1:]:
                if noise.search(l): continue
                if key and (not kre.search(l) or skipre.search(l)): continue
                l2 = re.sub(r'_STR_([0-9a-f]+)_\w*', _sub, l.rstrip()); l2 = _an(l2) if anno else l2; l2 = _fl(l2); print(l2); c += 1
                if c > mx: print('...truncated'); break
