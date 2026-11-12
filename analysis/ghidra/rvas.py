# usage: rvas.py <class-regex> [minRVAhex] [maxRVAhex] -> comma list of hex RVAs of matching methods (for run.sh decomp's 3rd arg)
import json, re, sys, os
d = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'analysis', 'script.json'), encoding='utf-8'))
rx = re.compile(sys.argv[1]); lo = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0; hi = int(sys.argv[3], 16) if len(sys.argv) > 3 else 1 << 40
print(','.join('%x' % a for a in sorted(set(m['Address'] for m in d['ScriptMethod'] if '$$' in m['Name'] and rx.search(m['Name'].split('$$')[0]) and lo <= m['Address'] <= hi))))
