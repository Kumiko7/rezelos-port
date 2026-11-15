"""Local stand-in for the sim server, for the real client in BlueStacks (S4/S5, 2026-11-15).

The installed client's shim (librzshim.so, docs/findings.md "API") sends every API call to 209.25.140.16: port 443 traffic
to :20001, port 8080 traffic to :20010, each connection opened by a 36-byte preamble `RZID` + 32 hex player ID, then TLS
or plain HTTP on either port (sniffed). The client accepts any certificate (Connection.OnRemoteCertificateValidation
returns true), so a self-signed one is enough. That address no longer serves the sim server; this server takes its place
once the address is local (analysis/scripts/redirect_on.ps1). API paths come under /socialsv/ or /bd/.

Requests are GET/POST `<endpoint>.do?param=<cipher>`; the cipher's key comes from the payload, so the fields decode
without the account key (fetch_scenario.encrypt). Answers, first match wins:
  1. analysis/overrides/server/<endpoint>.json  (hand-made answers for calls the cache never saw; each says why)
  2. archive/server/<endpoint>/<k=v,...>.json   (exact cached request)
  3. the cached response of that endpoint sharing the most k=v pairs (and the same section_id, if any)
  4. {} and a MISS line in the log
Static files under /ab/ and /bd/ come from archive/files/AssetBundle/ when present.
Every request and which answer it got is appended to archive/client_caps/server_log.jsonl.

usage: rz_local_server.py [bind_address]     (default 127.0.0.1; 209.25.140.16 once redirect_on.ps1 has run)
"""
import glob, hashlib, http.server, json, os, socket, socketserver, ssl, subprocess, sys, threading, time, urllib.parse

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
CACHE = os.path.join(ROOT, 'archive', 'server')
OVERRIDES = os.path.join(ROOT, 'analysis', 'overrides', 'server')
CAPS = os.path.join(ROOT, 'archive', 'client_caps')
FILES = os.path.join(ROOT, 'archive', 'files', 'AssetBundle')
TLS_PORT, HTTP_PORT = 20001, 20010
LOCK = threading.Lock()


def decode_param(param):
    """Inverse of fetch_scenario.encrypt: hex prefix(4 bytes) + XORed fields + md5 signature."""
    prefix, body = bytes.fromhex(param[:8]), bytes.fromhex(param[8:-32])
    xkey = hashlib.md5(prefix).digest()
    fields = bytes(b ^ xkey[i % 16] for i, b in enumerate(body)).decode('ascii', 'replace')
    return urllib.parse.parse_qsl(fields, keep_blank_values=True)


def log(entry):
    entry['time'] = time.strftime('%Y-%m-%d %H:%M:%S')
    with LOCK, open(os.path.join(CAPS, 'server_log.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps(entry, ensure_ascii=False) + '\n')
    print(entry.get('port'), entry.get('method'), entry.get('endpoint') or entry.get('path'), '->', entry.get('answer'),
          flush=True)


PLAY_ENDPOINTS = ('AdventureResume.do', 'AdventureSceneProgress.do')
QUEUE = {'mtime': None, 'finished': 0}          # queue position: AdventureFinish requests since play.json was written


def play(endpoint, res, how):
    """archive/client_caps/play.json {"scenario": <path>} puts that scenario file's lines into the resume / scene answers,
    so the client plays it (Login at tutorial step 3 resumes straight into the ADV player).
    {"queue": [<path>, ...]} plays the files one after another: when a section ends the client sends AdventureFinish,
    then asks AdventureSceneProgress for the next section, which gets the next file (a new section: effects and casts
    left by the previous file are gone)."""
    p = os.path.join(CAPS, 'play.json')
    if not os.path.exists(p):
        return res, how
    mtime = os.path.getmtime(p)
    if mtime != QUEUE['mtime']:
        QUEUE.update(mtime=mtime, finished=0)
    if endpoint == 'AdventureFinish.do':
        QUEUE['finished'] += 1
        return res, f'{how}+finished:{QUEUE["finished"]}'
    if endpoint not in PLAY_ENDPOINTS:
        return res, how
    cfg = json.load(open(p, encoding='utf-8'))
    queue = cfg.get('queue') or [cfg['scenario']]
    path = os.path.join(ROOT, queue[min(QUEUE['finished'], len(queue) - 1)])
    lines = json.load(open(path, encoding='utf-8'))
    # Route branches (several branches, none with a label) are picked by the route system before the section, not by
    # the player; the client would show them as an unlabelled choice. Keep only the chosen route (index, default 0).
    # Player choices: the tutorial-mode ADV player shows the choice card but does not take the drag (2026-11-15), so a
    # choice is decided here too when "decide_choices" is set: "choices" {scenario_id: index}, else index 0.
    route = cfg.get('route', 0)
    picks = {int(k): v for k, v in (cfg.get('choices') or {}).items()}
    for x in lines:
        bl = x.get('branch_list') or []
        if len(bl) > 1 and not any(b.get('msg_quote') or b.get('msg_quote_subject') for b in bl):
            x['branch_list'] = [bl[min(route, len(bl) - 1)]]
        elif len(bl) > 1 and cfg.get('decide_choices'):
            x['branch_list'] = [bl[min(picks.get(x['scenario_id'], 0), len(bl) - 1)]]
    start = [x for x in lines if x['scenario_id'] == cfg['start']][0] if cfg.get('start') else lines[0]
    first = start['uniq_id']                                     # SSSSCCCCNNNN: section, scene, scenario
    res = dict(res, scenario_list=lines, video_list=cfg.get('video_list', res.get('video_list', [])))
    res['adventure_data'] = dict(res.get('adventure_data') or {}, uniq_id=first, section_id=first // 10**8,
                                 scene_id=first // 10**4, scenario_id=start['scenario_id'], points=[0, 0, 0, 0])
    if res.get('user_data'):
        res['user_data'] = dict(res['user_data'], adventure_uid=first)
    return res, f'{how}+play:{os.path.basename(path)}'


def answer(endpoint, params):
    res, how = answer_base(endpoint, params)
    return play(endpoint, res, how)


def answer_base(endpoint, params):
    name = endpoint.replace('.do', '')
    p = os.path.join(OVERRIDES, name.replace('/', '_') + '.json')
    if os.path.exists(p):
        return json.load(open(p, encoding='utf-8'))['response'], 'override'
    d = os.path.join(CACHE, name.replace('/', '_'))
    if not os.path.isdir(d):                         # fetch scripts called e.g. common/GetBaseData.do
        d = os.path.join(CACHE, 'common_' + name.replace('/', '_'))
    want = [(k, v) for k, v in params if k != '_tm_']
    exact = os.path.join(d, ','.join(f'{k}={v}' for k, v in want) + '.json')
    if os.path.exists(exact):
        return json.load(open(exact, encoding='utf-8')), 'cache:' + os.path.basename(exact)
    best, score = None, -1
    want_set, wd = set(want), dict(want)
    for f in sorted(glob.glob(os.path.join(d, '*.json'))):
        if f.endswith('.decoded.json') or '@' in os.path.basename(f):
            continue
        have = set(tuple(kv.split('=', 1)) for kv in os.path.basename(f)[:-5].split(',') if '=' in kv)
        hd = dict(have)
        if any(k in wd and hd.get(k) not in (None, wd[k]) for k in ('type', 'section_id')):   # never a different thing
            continue
        s = len(want_set & have)
        if s > score:
            best, score = f, s
    if best:
        return json.load(open(best, encoding='utf-8')), f'near:{os.path.basename(best)}'
    return {}, 'MISS'


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def log_error(self, fmt, *a):             # malformed requests never reach do_GET
        if 'timed out' in fmt % a:            # an idle keep-alive connection, not an error
            return
        log({'port': self.server.server_address[1], 'answer': 'http-error', 'error': fmt % a,
             'raw': getattr(self, 'raw_requestline', b'')[:200].decode('latin-1')})

    def handle_any(self, method):
        try:
            self.handle_request(method)
        except Exception as e:
            log({'port': self.server.server_address[1], 'method': method, 'path': self.path, 'answer': 'handler-error',
                 'error': repr(e)})
            raise

    def handle_request(self, method):
        url = urllib.parse.urlsplit(self.path)
        body = b''
        if method == 'POST':
            body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        entry = {'port': self.server.server_address[1], 'method': method, 'path': url.path, 'rzid': self.connection_id,
                 'host': self.headers.get('Host')}
        if url.path.startswith('/ab/') or (url.path.startswith('/bd/') and not url.path.endswith('.do')):
            # /ab/Android/<asset_bundle_version>/<lang>/<name>: ab_list.txt, hash_file.txt, then bundles under assets/
            rest = url.path.split('/', 5)[5] if url.path.startswith('/ab/Android/') and url.path.count('/') >= 5 \
                else url.path.lstrip('/')
            local = os.path.normpath(os.path.join(FILES, urllib.parse.unquote(rest)))
            if not os.path.isfile(local):
                local = os.path.normpath(os.path.join(FILES, 'assets', urllib.parse.unquote(rest)))
            if local.startswith(os.path.normpath(FILES)) and os.path.isfile(local):
                data, entry['answer'] = open(local, 'rb').read(), 'file'
                self.reply(200, data, 'application/octet-stream')
            else:
                entry['answer'] = 'MISS-file'
                self.reply(404, b'not found', 'text/plain')
            log(entry)
            return
        if not url.path.endswith(('.do', '.json')):   # web pages (notice, terms, support): blank
            entry['answer'] = 'page'
            self.reply(200, b'<!doctype html><html><body></body></html>', 'text/html; charset=utf-8')
            log(entry)
            return
        qs = dict(urllib.parse.parse_qsl(url.query))
        if method == 'POST' and not qs.get('param'):
            qs.update(urllib.parse.parse_qsl(body.decode('ascii', 'replace')))
        try:
            params = decode_param(qs['param']) if qs.get('param') else []
        except Exception as e:
            params, entry['decode_error'] = [], repr(e)
        endpoint = url.path.lstrip('/')
        for root in ('socialsv/', 'bd/'):             # API roots (GetUrl's base_data_url is the game API root)
            if endpoint.startswith(root):             # our cache is keyed without them
                endpoint = endpoint[len(root):]
        res, entry['answer'] = answer(endpoint, params)
        entry.update(endpoint=endpoint, params=params)
        log(entry)
        self.reply(200, json.dumps(res, ensure_ascii=False).encode('utf-8'), 'application/json; charset=utf-8')

    def reply(self, code, data, ctype):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.handle_any('GET')

    def do_POST(self):
        self.handle_any('POST')


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, addr, tls):
        self.tls = tls
        super().__init__(addr, Handler)

    def get_request(self):
        sock, addr = self.socket.accept()
        return sock, addr

    def finish_request(self, sock, addr):
        """Strip the shim's preamble (if any), then TLS on the 443 port."""
        sock.settimeout(30)
        head = b''
        try:
            head = sock.recv(4, socket.MSG_PEEK)
            rzid = None
            if head == b'RZID':
                pre = b''
                while len(pre) < 36:
                    chunk = sock.recv(36 - len(pre))
                    if not chunk:
                        return
                    pre += chunk
                rzid = pre[4:].decode('ascii', 'replace')
            # TLS or plain on either port: some clients speak https to the 8080 port (first byte 0x16 = handshake)
            if sock.recv(1, socket.MSG_PEEK) == b'\x16':
                sock = self.tls.wrap_socket(sock, server_side=True)
            h = Handler.__new__(Handler)
            h.connection_id = rzid
            Handler.__init__(h, sock, addr, self)
        except Exception as e:
            log({'port': self.server_address[1], 'answer': 'conn-error', 'error': repr(e), 'head': head.hex()})


def tls_context():
    d = os.path.join(CAPS, 'tls')
    crt, key = os.path.join(d, 'server.crt'), os.path.join(d, 'server.key')
    if not os.path.exists(crt):
        os.makedirs(d, exist_ok=True)
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '3650', '-subj',
                        '/CN=rzi-sim.rezero-lim.com', '-keyout', key, '-out', crt], check=True, capture_output=True)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(crt, key)
    return ctx


def main():
    bind = sys.argv[1] if len(sys.argv) > 1 else '127.0.0.1'
    os.makedirs(CAPS, exist_ok=True)
    ctx = tls_context()
    servers = [Server((bind, TLS_PORT), ctx), Server((bind, HTTP_PORT), ctx)]
    for s in servers:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    print(f'listening on {bind}:{TLS_PORT} (TLS) and {bind}:{HTTP_PORT} (HTTP)', flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
