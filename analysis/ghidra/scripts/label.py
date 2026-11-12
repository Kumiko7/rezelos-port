# @category Il2Cpp
# Labels script.json addresses and creates a function at every ScriptMethod address.
# Run once on the imported program (image base 0): -postScript label.py <script.json>
import json, io, re, time
from ghidra.program.model.symbol import SourceType
from ghidra.program.model.address import AddressSet
from ghidra.app.cmd.disassemble import DisassembleCommand

args = getScriptArgs()
path = args[0]
d = json.load(io.open(path, 'r', encoding='utf-8'))
prog = currentProgram
af = prog.getAddressFactory().getDefaultAddressSpace()
st = prog.getSymbolTable()
fm = prog.getFunctionManager()
bad = re.compile(r'[^0-9A-Za-z_]', re.U)

def san(s, n=120):
    s = bad.sub('_', s)
    s = re.sub(r'_+', '_', s).strip('_')
    return (s[:n] or 'x')

def A(a):
    return af.getAddress(a)

print('image base', prog.getImageBase())
t0 = time.time()
# 1. disassemble all method entry points
entries = {}
for m in d['ScriptMethod']:
    entries.setdefault(m['Address'], m['Name'])
aset = AddressSet()
for a in entries:
    aset.add(A(a))
print('entries', len(entries))
DisassembleCommand(aset, None, True).applyTo(prog, monitor)
print('disassembled', time.time() - t0)
# 2. functions
n = 0
for a, name in sorted(entries.items()):
    ad = A(a)
    nm = san(name.replace('$$', '__'), 200)
    f = fm.getFunctionAt(ad)
    if f is None:
        try:
            f = createFunction(ad, nm)
        except Exception as e:
            f = None
    if f is not None:
        try:
            f.setName(nm, SourceType.USER_DEFINED)
        except Exception as e:
            pass
    else:
        try:
            st.createLabel(ad, nm, SourceType.USER_DEFINED)
        except Exception as e:
            pass
    n += 1
    if n % 20000 == 0:
        print('functions', n, time.time() - t0)
# 3. strings and metadata
for s in d['ScriptString']:
    ad = A(s['Address'])
    v = s['Value']
    try:
        st.createLabel(ad, 'STR_%x_%s' % (s['Address'], san(v, 48)), SourceType.USER_DEFINED)
        setEOLComment(ad, v[:200].replace('\n', '\n'))
    except Exception as e:
        pass
for s in d['ScriptMetadata']:
    ad = A(s['Address'])
    try:
        st.createLabel(ad, 'META_%x_%s' % (s['Address'], san(s['Name'], 100)), SourceType.USER_DEFINED)
    except Exception as e:
        pass
for s in d['ScriptMetadataMethod']:
    ad = A(s['Address'])
    try:
        st.createLabel(ad, 'MM_%x_%s' % (s['Address'], san(s['Name'], 100)), SourceType.USER_DEFINED)
    except Exception as e:
        pass
print('done', time.time() - t0)
