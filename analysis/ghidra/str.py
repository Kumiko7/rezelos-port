# usage: str.py hexaddr...   -> ScriptString value at that address (slot address as shown in labels STR_<hex>_)
import sys, json, os
d = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'analysis', 'script.json'), encoding='utf-8'))
m = {s['Address']: s['Value'] for s in d['ScriptString']}
for a in sys.argv[1:]:
    print(a, repr(m.get(int(a, 16))))
