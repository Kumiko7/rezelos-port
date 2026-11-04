"""Fetch adventure scenario data from the sim server via AdventureSceneProgress.do.

Request encoding mirrors SGNFW.Http.Connection.Encrypt:
  md5p   = MD5(fields)[:4]                       -> 8 hex chars
  key    = MD5(md5p bytes)                        (16 bytes)
  body   = hex(ASCII(fields)[i] ^ key[i % 16])
  sig    = MD5hex(fields + "{0}ABCDEFGHIJKLMN".format(EncryptKey)[2:9] + " ")
  param  = md5p + body + sig                      (sent as GET ?param=...)

usage: fetch_scenario.py <chapter_id> <section_id> <out_dir> [encrypt_key]
"""
import hashlib, json, os, sys, time, urllib.parse, urllib.request

HOST = 'rzi-sim.rezero-lim.com'
ADDR = 'http://209.25.140.16:20001'


def encrypt(fields, key):
    md5 = hashlib.md5(fields.encode()).digest()
    prefix = md5[:4]
    xkey = hashlib.md5(prefix).digest()
    body = bytes(b ^ xkey[i % 16] for i, b in enumerate(fields.encode('ascii')))
    salt = '{0}ABCDEFGHIJKLMN'.format(key)[2:9] + ' '
    sig = hashlib.md5((fields + salt).encode()).hexdigest()
    return prefix.hex() + body.hex() + sig


def add_field(fields, name, value):
    q = urllib.parse.quote_plus
    return f'{q(name)}={q(value)}' if not fields else f'{fields}&{q(name)}={q(value)}'


def request(endpoint, params, key):
    fields = ''
    for k, v in params:
        fields = add_field(fields, k, str(v))
    url = f'{ADDR}/{endpoint}?' + urllib.parse.urlencode({'param': encrypt(fields, key)})
    req = urllib.request.Request(url, headers={'Host': HOST, 'Accept-Encoding': 'identity',
                                               'User-Agent': 'UnityPlayer/2019.4 (UnityWebRequest/1.0)'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode('utf-8'))


def main():
    chapter, section, out_dir = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    key = sys.argv[4] if len(sys.argv) > 4 else ''
    res = request('AdventureSceneProgress.do', [
        ('chapter_id', chapter), ('section_id', section),
        ('is_section_start', 1), ('deck_idx', 0),
        ('_tm_', int(time.time() * 1000)),
    ], key)
    os.makedirs(out_dir, exist_ok=True)
    scen = res.get('scenario_list') or []
    print('scenario_list entries:', len(scen))
    path = os.path.join(out_dir, f'chapter{chapter:02d}_section{section:02d}.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(scen, f, ensure_ascii=False, indent=2)
    with open(path.replace('.json', '_response.json'), 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print('wrote', path)


if __name__ == '__main__':
    main()
