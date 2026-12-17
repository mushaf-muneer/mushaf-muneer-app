#!/usr/bin/env python3
"""publish-bundle — نشر / رجوع / إيقاف حزمة واجهة التطبيق (OTA bundle).

الاستخدام:
  publish-bundle.py publish  --file bundle.html --version 2026.12.17-1 --notes "…" [--min-app-code 34]
                             [--github-url https://github.com/…/mushaf] [--no-deploy]
  publish-bundle.py rollback --to 2026.12.10-3 [--no-deploy]
  publish-bundle.py disable  [--no-deploy]
  publish-bundle.py enable   [--no-deploy]
  publish-bundle.py status
  publish-bundle.py versions

المسارات المنشورة:
  /app/bundle.json                 مستند الإصدار (no-cache)
  /app/b/<version>/mushaf          الحزمة (immutable)
  /app/versions.json               آخر ١٠ نسخ (للوحة)
"""
import argparse, hashlib, json, os, shutil, subprocess, sys, time, datetime

SITE = os.environ.get('SITE_DIR', '/downloads/deploy/public')
APP = os.path.join(SITE, 'app')
B = os.path.join(APP, 'b')
DOC = os.path.join(APP, 'bundle.json')
VERS = os.path.join(APP, 'versions.json')
DEPLOY_DIR = os.path.dirname(SITE.rstrip('/')) or '/downloads/deploy'
FIREBASE = '/home/sandbox/fbtools/node_modules/.bin/firebase'
SA = '/downloads/.secrets/sa.json'
BASE = 'https://mushaf-muneer.web.app/app'
KEEP = 10


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 16), b''):
            h.update(chunk)
    return h.hexdigest()


def read_doc():
    try:
        return json.load(open(DOC))
    except Exception:
        return {}


def write_doc(doc):
    os.makedirs(APP, exist_ok=True)
    with open(DOC, 'w') as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write('\n')


def list_versions():
    if not os.path.isdir(B):
        return []
    out = []
    for name in os.listdir(B):
        f = os.path.join(B, name, 'mushaf')
        if os.path.isfile(f):
            st = os.stat(f)
            out.append({'version': name, 'size': st.st_size,
                        'sha256': sha(f),
                        'published_at': datetime.datetime.fromtimestamp(st.st_mtime, datetime.timezone.utc)
                                        .strftime('%Y-%m-%dT%H:%M:%SZ')})
    out.sort(key=lambda x: x['published_at'], reverse=True)
    return out


def write_versions():
    v = list_versions()
    os.makedirs(APP, exist_ok=True)
    json.dump(v, open(VERS, 'w'), ensure_ascii=False, indent=1)
    return v


def prune():
    vs = list_versions()
    for old in vs[KEEP:]:
        shutil.rmtree(os.path.join(B, old['version']), ignore_errors=True)
        print('pruned', old['version'])


def deploy():
    env = dict(os.environ, GOOGLE_APPLICATION_CREDENTIALS=SA)
    r = subprocess.run([FIREBASE, 'deploy', '--only', 'hosting', '--project', 'mushaf-muneer',
                        '--non-interactive'], cwd=DEPLOY_DIR, env=env,
                       capture_output=True, text=True)
    tail = (r.stdout or '').strip().splitlines()[-3:]
    print('deploy rc=%d' % r.returncode)
    for line in tail:
        print('  ' + line)
    if r.returncode != 0:
        print((r.stderr or '')[-800:])
        sys.exit(1)


def cmd_publish(a):
    if not os.path.isfile(a.file):
        sys.exit('ملف الحزمة مش موجود: ' + a.file)
    size = os.path.getsize(a.file)
    if size > 3 * 1024 * 1024:
        sys.exit('الحزمة أكبر من 3MB — مرفوضة (حد الحماية).')
    dst_dir = os.path.join(B, a.version)
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, 'mushaf')
    shutil.copyfile(a.file, dst)
    h = sha(dst)
    site_url = '%s/b/%s/mushaf' % (BASE, a.version)
    doc = {
        'version': a.version,
        'sha256': h,
        'size': size,
        'min_app_code': a.min_app_code,
        'url': a.github_url or site_url,
        'fallback_url': site_url,
        'notes': a.notes or '',
        'disabled': False,
        'published_at': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
    }
    write_doc(doc)
    write_versions()
    prune()
    print(json.dumps(doc, ensure_ascii=False, indent=1))
    if size > 700 * 1024:
        print('تحذير: الحجم %d بايت أكبر من هدف 700KB.' % size)
    if not a.no_deploy:
        deploy()


def cmd_rollback(a):
    src = os.path.join(B, a.to, 'mushaf')
    if not os.path.isfile(src):
        sys.exit('النسخة %s مش موجودة في app/b/ — النسخ المتاحة: %s'
                 % (a.to, ', '.join(v['version'] for v in list_versions())))
    doc = read_doc()
    site_url = '%s/b/%s/mushaf' % (BASE, a.to)
    doc.update({'version': a.to, 'sha256': sha(src), 'size': os.path.getsize(src),
                'url': site_url, 'fallback_url': site_url, 'disabled': False,
                'notes': 'رجوع للنسخة %s' % a.to,
                'published_at': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})
    write_doc(doc)
    write_versions()
    print(json.dumps(doc, ensure_ascii=False, indent=1))
    if not a.no_deploy:
        deploy()


def cmd_disable(a):
    doc = read_doc()
    if not doc:
        sys.exit('مفيش مستند إصدار منشور.')
    doc['disabled'] = True
    write_doc(doc)
    print('disabled=true (النسخة %s لسه مسجّلة، بس التطبيق مش هيحمّلها)' % doc.get('version'))
    if not a.no_deploy:
        deploy()


def cmd_enable(a):
    doc = read_doc()
    if not doc:
        sys.exit('مفيش مستند إصدار منشور.')
    doc['disabled'] = False
    write_doc(doc)
    print('disabled=false')
    if not a.no_deploy:
        deploy()


def cmd_status(a):
    print(json.dumps(read_doc(), ensure_ascii=False, indent=1))


def cmd_versions(a):
    for v in list_versions():
        print('%-18s %8d  %s  %s' % (v['version'], v['size'], v['sha256'][:12], v['published_at']))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('publish')
    p.add_argument('--file', required=True)
    p.add_argument('--version', required=True)
    p.add_argument('--notes', default='')
    p.add_argument('--min-app-code', type=int, default=34)
    p.add_argument('--github-url', default='')
    p.add_argument('--no-deploy', action='store_true')
    p.set_defaults(func=cmd_publish)
    r = sub.add_parser('rollback')
    r.add_argument('--to', required=True)
    r.add_argument('--no-deploy', action='store_true')
    r.set_defaults(func=cmd_rollback)
    d = sub.add_parser('disable'); d.add_argument('--no-deploy', action='store_true'); d.set_defaults(func=cmd_disable)
    e = sub.add_parser('enable'); e.add_argument('--no-deploy', action='store_true'); e.set_defaults(func=cmd_enable)
    sub.add_parser('status').set_defaults(func=cmd_status)
    sub.add_parser('versions').set_defaults(func=cmd_versions)
    a = ap.parse_args()
    a.func(a)


main()
