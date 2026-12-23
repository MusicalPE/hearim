# 시험용 가짜 실시간 데이터베이스 (주소로 읽고 쓰기 + 규칙 흉내): python3 mockdb.py [포트]
# 규칙 흉내: 설문 meta 는 주인(auth=uid)만, 답은 open 일 때만, 답 지우기는 주인만. 실제 규칙은 database.rules.json
import json, sys, time, re, copy, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
DB = {}
def get(path):
    cur = DB
    for k in path:
        if not isinstance(cur, dict) or k not in cur: return None
        cur = cur[k]
    return cur
def put(path, val):
    if not path: DB.clear(); DB.update(val or {}); return
    cur = DB
    for k in path[:-1]: cur = cur.setdefault(k, {})
    if val is None: cur.pop(path[-1], None)
    else: cur[path[-1]] = val
    for i in range(len(path) - 1, 0, -1):   # 빈 가지는 없앰 (실제 데이터베이스처럼)
        node = get(path[:i])
        if node == {}: put(path[:i], None)
def sv(v):
    if isinstance(v, dict):
        if v == {'.sv': 'timestamp'}: return int(time.time() * 1000)
        return {k: sv(x) for k, x in v.items()}
    if isinstance(v, list): return {str(i): sv(x) for i, x in enumerate(v) if x is not None}
    return v
def allowed(path, val, auth):
    if path[:1] == ['__reset']: return True
    if path[:1] == ['users']: return len(path) >= 2 and auth == path[1]
    if path[:1] == ['keys']:   # 정답: 그 설문을 만든 사람만
        m = get(['polls', path[1], 'meta']) if len(path) >= 2 else None
        return bool(auth) and m is not None and m.get('owner') == auth and len(path) == 2 and (val is None or (isinstance(val, dict) and set(val) == {'a'} and isinstance(val['a'], int) and 0 <= val['a'] <= 5))
    if path[:1] in (['seats'], ['skeys'], ['scores']) and len(path) >= 2:   # 퀴즈: 번호표·번호 열쇠·점수
        m = get(['polls', path[1], 'meta']); owner = bool(auth) and m is not None and m.get('owner') == auth
        if path[0] == 'scores': return owner
        if len(path) == 2: return owner and val is None
        if len(path) != 3 or not re.match(r'^[0-9]{1,2}$', path[2]): return False
        if val is None: return owner
        good = isinstance(val, str) and re.match(r'^[a-z0-9]{6}$' if path[0] == 'seats' else r'^[a-z0-9]{16}$', val) is not None
        return good and (get(path) is None or owner)
    if path[:1] != ['polls'] or len(path) < 3 or not re.match(r'^[a-z0-9]{6}$', path[1]): return False
    meta = get(['polls', path[1], 'meta'])
    if path[2] == 'meta':
        if not auth: return False
        if meta is None: return len(path) == 3 and isinstance(val, dict) and val.get('owner') == auth
        return meta.get('owner') == auth
    if path[2] == 'votes':
        owner = bool(auth) and meta is not None and meta.get('owner') == auth
        if len(path) == 3: return val is None and owner
        if not re.match(r'^[a-z0-9]{12,24}$', path[3]): return False
        if val is None: return owner
        if not (len(path) == 4 and meta is not None and meta.get('open') is True and meta.get('rev') is None and isinstance(val, dict)): return False
        if 'a' in val:   # 적어서 내기: 답 1~5개, 20자까지
            a = val['a']; a = list(a.values()) if isinstance(a, dict) else a
            return isinstance(a, list) and 1 <= len(a) <= 5 and all(isinstance(x, str) and 1 <= len(x) <= 20 for x in a) and set(val) <= {'a', 'at'}
        if 'm' in val:   # 여러 개 고르기: 보기 번호 목록
            mm = val['m']; mm = list(mm.values()) if isinstance(mm, dict) else mm
            return isinstance(mm, list) and 1 <= len(mm) <= 10 and all(isinstance(x, int) and 0 <= x <= 9 for x in mm) and set(val) <= {'m', 't', 'at'} and len(str(val.get('t', ''))) <= 200
        return isinstance(val.get('c'), int) and 0 <= val['c'] <= 9 and len(str(val.get('t', ''))) <= 200
    return False
# 신청 받기 규칙: 여러 자리를 한 번에 쓰는 PATCH 도 있어서, 쓰기 전(DB)과 쓴 뒤(nd)를 함께 보고 판단
def at_(d, path):
    for k in path:
        if not isinstance(d, dict) or k not in d: return None
        d = d[k]
    return d
def ap_allowed(path, val, auth, nd):
    if len(path) < 2: return False
    pid = path[1]; m = get(['polls', pid, 'meta']) or {}; owner = bool(auth) and m.get('owner') == auth
    if len(path) == 2: return owner and val is None
    str_ok = lambda v, a, b: isinstance(v, str) and a <= len(v) <= b
    if path[0] == 'apply':
        if path[2] == 'open': return owner and len(path) == 3
        if path[2] != 's' or len(path) < 4: return False
        n = path[3]; info = at_(DB, ['ainfo', pid, n]) or {}
        if len(path) == 4:
            return get(path) is None and isinstance(val, dict) and set(val) <= {'k', 'at', 'w'} and bool(re.match(r'^[a-z0-9]{8}$', val.get('k', ''))) and m.get('type') == 'apply' and m.get('open') is True and at_(DB, ['apply', pid, 'open', n]) is True and at_(nd, ['ainfo', pid, n]) is not None
        if len(path) == 5 and path[4] == 'x':
            return (owner and val in (None, True, False)) or (get(path) is None and val is True and bool(info.get('pw')) and at_(nd, ['ainfo', pid, n, 'c']) == info['pw'])
        return False
    n = path[2]
    if len(path) == 3:
        if owner and val is None: return True
        good = isinstance(val, dict) and set(val) <= {'org', 'pos', 'name', 'tel', 'pw', 'at'} and str_ok(val.get('org'), 1, 40) and str_ok(val.get('pos'), 1, 20) and str_ok(val.get('name'), 1, 20) and bool(re.match(r'^[a-z0-9]{20}$', val.get('pw', ''))) and ('tel' not in val or bool(re.match(r'^[0-9-]{9,14}$', val['tel'])))
        return good and get(path) is None and at_(DB, ['apply', pid, 's', n]) is None and at_(nd, ['apply', pid, 's', n]) is not None
    if len(path) == 4:
        if owner: return True
        pw = at_(DB, ['ainfo', pid, n, 'pw']); return path[3] == 'c' and get(path) is None and pw is not None and val == pw
    return False
LOCK = threading.Lock()
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def out(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self.send_header('Content-Type', 'application/json'); self.send_header('Access-Control-Allow-Origin', '*'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def parts(self):
        u = urlparse(self.path); p = u.path
        if p.endswith('.json'): p = p[:-5]
        return [x for x in p.split('/') if x], (parse_qs(u.query).get('auth') or [''])[0]
    def do_OPTIONS(self):
        self.send_response(204); self.send_header('Access-Control-Allow-Origin', '*'); self.send_header('Access-Control-Allow-Methods', 'GET,PUT,PATCH,DELETE,OPTIONS'); self.send_header('Access-Control-Allow-Headers', 'Content-Type'); self.end_headers()
    def do_GET(self):
        path, auth = self.parts()
        if path[:1] == ['users'] and (len(path) < 2 or auth != path[1]): return self.out(401, {'error': 'Permission denied'})
        if path == ['polls']: return self.out(401, {'error': 'Permission denied'})
        if path[:1] == ['ainfo'] or path == ['apply']:   # 신청 정보는 만든 사람만
            m = get(['polls', path[1], 'meta']) if len(path) >= 2 else None
            if auth != '__admin' and not (path[0] == 'ainfo' and auth and m is not None and m.get('owner') == auth): return self.out(401, {'error': 'Permission denied'})
        if path[:1] == ['skeys'] or (path[:1] == ['scores'] and len(path) < 3):   # 번호 열쇠는 만든 사람만 · 점수는 통째로 못 읽음
            m = get(['polls', path[1], 'meta']) if len(path) >= 2 else None
            if auth != '__admin' and not (path[0] == 'skeys' and auth and m is not None and m.get('owner') == auth): return self.out(401, {'error': 'Permission denied'})
        if path[:1] == ['keys']:
            m = get(['polls', path[1], 'meta']) if len(path) >= 2 else None
            if auth != '__admin' and not (auth and m is not None and m.get('owner') == auth): return self.out(401, {'error': 'Permission denied'})   # __admin: 시험에서 지워졌는지 들여다볼 때만
        self.out(200, get(path))
    def write(self, val):
        path, auth = self.parts()
        if path == ['__reset']: DB.clear(); return self.out(200, {})
        if path[:1] in (['apply'], ['ainfo']): return self.multi({'/'.join(path): val}, auth, val)
        if not allowed(path, val, auth): return self.out(401, {'error': 'Permission denied'})
        put(path, val); self.out(200, val)
    def do_PUT(self):
        n = int(self.headers.get('Content-Length') or 0); self.write(sv(json.loads(self.rfile.read(n) or b'null')))
    def do_DELETE(self): self.write(None)
    def multi(self, ups, auth, ret):
        with LOCK:
            old = copy.deepcopy(DB); ps = {tuple(x for x in k.split('/') if x): v for k, v in ups.items()}
            for k, v in ps.items(): put(list(k), v)
            nd = copy.deepcopy(DB); DB.clear(); DB.update(old)
            if not all(k[0] in ('apply', 'ainfo') and ap_allowed(list(k), v, auth, nd) for k, v in ps.items()): code = 401
            else: DB.clear(); DB.update(nd); code = 200
        self.out(code, ret if code == 200 else {'error': 'Permission denied'})
    def do_PATCH(self):
        path, auth = self.parts(); n = int(self.headers.get('Content-Length') or 0); v = sv(json.loads(self.rfile.read(n) or b'{}'))
        if path: return self.out(401, {'error': 'Permission denied'})
        self.multi(v, auth, v)
ThreadingHTTPServer(('127.0.0.1', int(sys.argv[1]) if len(sys.argv) > 1 else 8931), H).serve_forever()
