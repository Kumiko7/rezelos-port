"""Caching client for the sim server.

Every response is saved under archive/server/<endpoint>/<name>.json and reused
on later calls, so the server is only asked once for the same thing. Pass
`cache=None` for stateful calls that must always hit the server (they are
still saved, with a timestamped name).

Transport is curl: Python's HTTP client gets reset/stalled by this server.
Requests are sequential; concurrent requests stall it.
"""
import json, os, re, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_scenario import ADDR, HOST, add_field, encrypt

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive', 'server')


def _path(endpoint, name):
    d = os.path.join(ROOT, endpoint.replace('.do', '').replace('/', '_'))
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, re.sub(r'[^\w.=,-]', '_', name) + '.json')


def default_name(params):
    return ','.join(f'{k}={v}' for k, v in params) or 'all'


def call(endpoint, params=(), cache='', retries=6):
    """cache='' -> name from params; cache=str -> that name; cache=None -> no reuse."""
    name = default_name(params) if cache == '' else cache
    if name is not None and os.path.exists(_path(endpoint, name)):
        with open(_path(endpoint, name), encoding='utf-8') as f:
            return json.load(f)
    fields = ''
    for k, v in list(params) + [('_tm_', int(time.time() * 1000))]:
        fields = add_field(fields, k, str(v))
    url = f'{ADDR}/{endpoint}?param={encrypt(fields, "")}'
    for attempt in range(retries):
        p = subprocess.run(['curl', '-s', '-m', '30', '-H', f'Host: {HOST}', '-A', 'UnityPlayer', url],
                           capture_output=True)
        try:
            res = json.loads(p.stdout.decode('utf-8'))
            break
        except ValueError:
            time.sleep(2 ** attempt)
    else:
        raise RuntimeError(f'{endpoint} {params}: no valid response')
    if name is None:
        name = f'{default_name(params)}@{time.strftime("%Y%m%d-%H%M%S")}-{time.perf_counter_ns() % 10**6}'
    with open(_path(endpoint, name), 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    return res
