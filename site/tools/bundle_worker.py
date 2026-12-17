#!/usr/bin/env python3
"""bundle_worker — ينفّذ طلبات حزمة الواجهة (رجوع / إيقاف / تشغيل) المكتوبة في admin_actions.

بيتشغّل من GitHub Actions كل ١٠ دقايق (أو يدويًا)، ومحتاج:
  GOOGLE_APPLICATION_CREDENTIALS = service account (Firestore + Hosting)
  FIREBASE_BIN                   = مسار firebase-tools (اختياري)

الاستخدام:
  bundle_worker.py            # نفّذ الطلبات المعلّقة
  bundle_worker.py --dry-run  # اقرا واطبع الخطة من غير تنفيذ أو كتابة
"""
import json, os, subprocess, sys, datetime, urllib.request, urllib.error

PROJ = 'mushaf-muneer'
FS = 'https://firestore.googleapis.com/v1/projects/%s/databases/(default)/documents' % PROJ
TOKEN_URL = 'https://oauth2.googleapis.com/token'
SCOPES = 'https://www.googleapis.com/auth/datastore https://www.googleapis.com/auth/firebase.hosting'
SA_PATH = os.environ.get('GOOGLE_APPLICATION_CREDENTIALS', '')
REPO = os.environ.get('REPO_ROOT', os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def token():
    import jwt  # PyJWT موجود في بيئة الـAction بعد pip install
    sa = json.load(open(SA_PATH))
    now = int(__import__('time').time())
    claims = {'iss': sa['client_email'], 'scope': SCOPES, 'aud': sa['token_uri'], 'iat': now, 'exp': now + 3600}
    assertion = jwt.encode(claims, sa['private_key'], algorithm='RS256')
    if isinstance(assertion, bytes):
        assertion = assertion.decode()
    body = ('grant_type=urn:ietf:params:oauth:grant-type:jwt-bearer&assertion=' + assertion).encode()
    r = urllib.request.Request(sa['token_uri'], data=body,
                               headers={'content-type': 'application/x-www-form-urlencoded'})
    with urllib.request.urlopen(r, timeout=30) as f:
        return json.loads(f.read().decode())['access_token']


def api(url, method='GET', body=None, tok=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={'authorization': 'Bearer ' + tok, 'content-type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=45) as f:
            return f.status, json.loads(f.read().decode() or '{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or '{}')
        except Exception:
            return e.code, {}


def pending(tok):
    q = {'structuredQuery': {'from': [{'collectionId': 'admin_actions'}],
                             'where': {'fieldFilter': {'field': {'fieldPath': 'status'},
                                                       'op': 'EQUAL', 'value': {'stringValue': 'pending'}}},
                             'limit': 10}}
    st, rows = api(FS + ':runQuery', 'POST', q, tok)
    out = []
    if st != 200:
        print('runQuery', st, rows)
        return out
    for r in rows:
        d = r.get('document')
        if not d:
            continue
        f = d.get('fields', {})
        def g(k):
            v = f.get(k, {})
            for t in ('stringValue', 'integerValue', 'booleanValue'):
                if t in v:
                    return v[t]
            return ''
        typ = g('type')
        if typ not in ('bundle.rollback', 'bundle.disable', 'bundle.enable'):
            continue
        out.append({'id': d['name'].split('/')[-1], 'type': typ, 'version': g('version'),
                    'by': g('requested_by')})
    return out


def run(cmd, cwd):
    print('+', ' '.join(cmd))
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    print(r.stdout[-1500:])
    if r.returncode != 0:
        print(r.stderr[-1500:])
    return r.returncode


def main():
    dry = '--dry-run' in sys.argv
    tok = token()
    jobs = pending(tok)
    print('pending bundle actions:', len(jobs))
    if not jobs:
        return
    script = os.path.join(REPO, 'site', 'tools', 'publish_bundle.py')
    site = os.path.join(REPO, 'site')
    deploy_dir = os.path.join(REPO, 'site')  # publish.sh بيبني public/ من site/
    for j in jobs:
        if j['type'] == 'bundle.rollback':
            cmd = [sys.executable, script, 'rollback', '--to', j['version'], '--no-deploy']
        elif j['type'] == 'bundle.disable':
            cmd = [sys.executable, script, 'disable', '--no-deploy']
        else:
            cmd = [sys.executable, script, 'enable', '--no-deploy']
        env = dict(os.environ, SITE_DIR=os.path.join(site, 'app') + '/..')
        print('\n== job', j['id'], j['type'], j['version'] or '', '| by', j['by'])
        if dry:
            print('   dry-run: ', ' '.join(cmd))
            continue
        rc = subprocess.run(cmd, capture_output=True, text=True,
                            env=dict(os.environ, SITE_DIR=site)).returncode
        ok = rc == 0
        if ok:
            ok = run(['bash', os.path.join(site, 'publish.sh')], site) == 0
        status = 'done' if ok else 'failed'
        api(FS + '/admin_actions/' + j['id'] + '?updateMask.fieldPaths=status&updateMask.fieldPaths=finished_at',
            'PATCH', {'fields': {'status': {'stringValue': status},
                                 'finished_at': {'integerValue': str(int(__import__('time').time() * 1000))}}}, tok)
        api(FS + '/audit_log', 'POST', {'fields': {
            'action': {'stringValue': j['type']},
            'target': {'stringValue': j['version'] or 'bundle'},
            'meta': {'stringValue': 'worker: ' + status},
            'actor': {'stringValue': 'bundle-worker'},
            'uid': {'stringValue': 'bundle-worker'},
            'at': {'integerValue': str(int(__import__('time').time() * 1000))}}}, tok)
        print('   ->', status)


main()
