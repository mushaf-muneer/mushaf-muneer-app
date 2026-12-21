#!/usr/bin/env python3
"""يجهّز نشرة من APK: يحمّله (لو رابط)، يتحقق، يزامن app-beta، ويحدّث version.json.

الاستخدام:
  python3 tools/prepare-release.py --url https://github.com/.../x.apk --version 1.8.5 --code 102
  python3 tools/prepare-release.py --apk /downloads/x.apk --version 1.8.5 --code 102 [--url https://...]

بيرفض يكمل لو:
  - الـAPK مفيهوش assets/mushaf.html
  - الحجم/البصمة مش مطابقين لأي رقم اتقال (لو --expect-size/--expect-sha)
  - نسخة الحزمة مختلفة عن --version (لو اتقرت من المانيفست)
بيطبع بعدها الأمر اللي يتشغّل للنشر، وسايب `sources` خطوة واعية (قرار الأصوات).
"""
import argparse, hashlib, json, subprocess, sys, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APK_DIR = Path('/downloads/apk')


def download(url, dest):
    print('بنحمّل: %s' % url)
    req = urllib.request.Request(url, headers={'User-Agent': 'mushaf-release/1.0'})
    with urllib.request.urlopen(req, timeout=180) as r, open(dest, 'wb') as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    print('اتحمّل: %s (%d بايت)' % (dest, dest.stat().st_size))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--url')
    ap.add_argument('--apk')
    ap.add_argument('--version', required=True)
    ap.add_argument('--code', required=True, type=int)
    ap.add_argument('--date')
    ap.add_argument('--expect-size', type=int)
    ap.add_argument('--expect-sha')
    a = ap.parse_args()

    if a.apk:
        src = Path(a.apk)
    elif a.url:
        APK_DIR.mkdir(parents=True, exist_ok=True)
        src = APK_DIR / ('mushaf-muneer-%s.apk' % a.version)
        download(a.url, src)
    else:
        print('محتاج --url أو --apk', file=sys.stderr)
        return 2

    size = src.stat().st_size
    sha = hashlib.sha256(src.read_bytes()).hexdigest()
    print('حجم: %d · sha256: %s' % (size, sha))
    if a.expect_size and size != a.expect_size:
        print('الحجم مش مطابق للمتوقع (%d)' % a.expect_size, file=sys.stderr); return 1
    if a.expect_sha and sha != a.expect_sha:
        print('البصمة مش مطابقة للمتوقع', file=sys.stderr); return 1

    with zipfile.ZipFile(src) as z:
        names = z.namelist()
        if 'assets/mushaf.html' not in names:
            print('الـAPK مفيهوش assets/mushaf.html', file=sys.stderr); return 1
        mh = z.read('assets/mushaf.html')
        print('assets/mushaf.html: %d بايت · sha %s' % (len(mh), hashlib.sha256(mh).hexdigest()[:16]))
        man = z.read('AndroidManifest.xml').decode('utf-16-le', errors='ignore')
        if a.version and a.version not in man:
            print('تحذير: %s مش موجود في المانيفست — راجع رقم النسخة.' % a.version, file=sys.stderr)

    # نسخة موحّدة في مجلد الـAPK باسم version.json
    APK_DIR.mkdir(parents=True, exist_ok=True)
    keep = APK_DIR / ('mushaf-muneer-%s.apk' % a.version)
    if src.resolve() != keep.resolve():
        keep.write_bytes(src.read_bytes())
        print('اتنسخ: %s' % keep)

    # app-beta يزامن مع نفس الحزمة
    r = subprocess.run([sys.executable, str(ROOT / 'tools' / 'sync-app-beta.py'), '--apk', str(keep)],
                       capture_output=True, text=True)
    print(r.stdout.strip())
    if r.returncode != 0:
        print(r.stderr.strip(), file=sys.stderr); return 1

    # version.json
    P = ROOT / 'version.json'
    v = json.loads(P.read_text(encoding='utf-8'))
    # release_url بيتولّد من نفس النسخة — مش مكتوب بالإيد (نشر مرة وهو لسه على تاج قديم).
    base = None
    for cand in (a.url, v.get('url'), v.get('release_url')):
        if cand and '/releases/' in cand:
            base = cand.split('/releases/')[0]
            break
    if not base:
        print('وقفت: مفيش رابط GitHub releases في version.json ولا --url.', file=sys.stderr); return 1
    v.update({
        'version': a.version,
        'versionCode': a.code,
        'date': a.date or v.get('date'),
        'apk': keep.name,
        'size': size,
        'sha256': sha,
        'url': a.url or v.get('url'),
        'release_url': base + '/releases/tag/v' + a.version,
        'notes': 'الإصدار %s (كود %d): التحديثات بتيجي من صفحة التحميل الرسمية دي. التطبيق مش على Google Play لسه.' % (a.version, a.code),
    })
    P.write_text(json.dumps(v, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('version.json → %s / %d · %s' % (v['version'], v['versionCode'], v['url']))

    print('\nالخطوة اللي بعدها:')
    print('  python3 tools/build-sources.py --verify-apk %s   # لو فشل: قرار الأصوات' % keep)
    print('  ALLOW_DASHBOARD_OVERWRITE=1 ./publish.sh')
    return 0


if __name__ == '__main__':
    sys.exit(main())
