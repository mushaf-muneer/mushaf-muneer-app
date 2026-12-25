#!/usr/bin/env python3
"""يزامن نسخة الويب /app-beta مع الـAPK نفسه.

الاستخدام:
  python3 tools/sync-app-beta.py --apk /downloads/apk/mushaf-muneer-X.Y.Z.apk
  python3 tools/sync-app-beta.py --apk ... --check   # فحص بس، من غير كتابة

ليه: /app-beta/mushaf هو نسخة ويب من assets/mushaf.html اللي جوه الـAPK.
لو اتنسخ مرة بالإيد، بيفضل يقدم عن البناء الجديد بصمت. الأمر ده بيخلي
الملف نسخة طبق الأصل من الـAPK، وpublish.sh بيرفض ينشر لو الاتنين مختلفين.

الفحص (--check) بيقارن **كل** الأصول اللي الـHTML بيقراها من نفس المسار،
مش الـHTML بس: data/ وtiles/ وpages/ وaudio/ وfonts/. الخطوط بالذات
(من vc109) بقت ملفات مش base64 جوه الـHTML — لو ملف خط ناقص، المتصفح
بيرجع لخط النظام بصمت بدل ما يبان الخط الصح.
"""
import argparse, hashlib, re, shutil, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / 'app-beta'
TARGET = DEST / 'mushaf.html'
# مجلدات أصول بيقراها mushaf.html من نفس المسار — بتتزامن مع الـAPK
ASSET_DIRS = ['data', 'tiles', 'pages', 'fonts', 'audio', 'hadith']
# الخطوط بتتزامن بس لما الـHTML يطلبها كملفات (من vc109). قبل كده الخطوط base64
# جوه الـHTML، ونسخ مجلد fonts/ بيفضل ملفات مش مستخدمة على اللايف.
FONT_REF = re.compile(r"url\(\s*['\"]?fonts/")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def wanted(z, names, d):
    prefix = 'assets/%s/' % d
    return {n[len(prefix):]: n for n in names if n.startswith(prefix) and not n.endswith('/')}


def check_dir(z, names, d):
    """يرجّع (عدد المطلوب، قائمة المشاكل) للأصل d مقابل الـAPK."""
    want = wanted(z, names, d)
    outdir = DEST / d
    problems = []
    for rel, n in want.items():
        out = outdir / rel
        if not out.is_file():
            problems.append('ناقص: %s/%s' % (d, rel))
        elif out.read_bytes() != z.read(n):
            problems.append('مختلف: %s/%s' % (d, rel))
    if outdir.is_dir():
        for p in outdir.rglob('*'):
            if p.is_file() and str(p.relative_to(outdir)) not in want:
                problems.append('زايد (مش في البناء): %s/%s' % (d, str(p.relative_to(outdir))))
    return len(want), problems


def sync_dir(z, names, d):
    want = wanted(z, names, d)
    outdir = DEST / d
    if not want and not outdir.is_dir():
        print('  %-6s 0 ملف' % d)
        return
    outdir.mkdir(parents=True, exist_ok=True)
    changed = 0
    for rel, n in want.items():
        out = outdir / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        b = z.read(n)
        if not out.is_file() or out.read_bytes() != b:
            out.write_bytes(b); changed += 1
    extra = [p for p in outdir.rglob('*') if p.is_file() and str(p.relative_to(outdir)) not in want]
    for p in extra:
        p.unlink()
    print('  %-6s %d ملف (%d اتغيّر، %d اتشال)' % (d, len(want), changed, len(extra)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apk', required=True)
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    apk = Path(a.apk)
    if not apk.is_file():
        print('مفيش ملف APK: %s' % apk, file=sys.stderr); return 2

    with zipfile.ZipFile(apk) as z:
        names = z.namelist()
        src = 'assets/mushaf.html'
        if src not in names:
            print('الـAPK مفيهوش %s' % src, file=sys.stderr); return 2
        data = z.read(src)
        print('APK  : %s' % apk.name)
        print('من APK: %d بايت · sha256 %s' % (len(data), sha(data)[:16]))
        cur = TARGET.read_bytes() if TARGET.is_file() else b''
        print('في الريبو: %d بايت · sha256 %s' % (len(cur), sha(cur)[:16] if cur else '-'))
        same = sha(cur) == sha(data)
        print('مطابق: %s' % ('أيوه' if same else 'لأ'))

        needs_fonts = bool(FONT_REF.search(data.decode('utf-8', 'ignore')))
        dirs = [d for d in ASSET_DIRS if d != 'fonts' or needs_fonts]
        print('الخطوط كملفات في الـHTML: %s' % ('أيوه' if needs_fonts else 'لأ (base64) — مجلد fonts مش بيتزامن'))

        if a.check:
            bad = 0 if same else 1
            for d in dirs:
                n, problems = check_dir(z, names, d)
                if problems:
                    bad = 1
                    print('  %-6s %d ملف — %d مشكلة' % (d, n, len(problems)))
                    for p in problems[:10]:
                        print('      ✗ ' + p)
                else:
                    print('  %-6s %d ملف — مطابق' % (d, n))
            return bad

        if not same:
            DEST.mkdir(parents=True, exist_ok=True)
            TARGET.write_bytes(data)
            print('اتكتب: %s' % TARGET)

        for d in dirs:
            sync_dir(z, names, d)
        if not needs_fonts:
            # مانسيبش مجلد fonts قديم من بناء سابق متزامن — اللايف مش بيستخدمه
            stale = DEST / 'fonts'
            if stale.is_dir():
                shutil.rmtree(stale)
                print('  fonts  اتشال (مش مستخدم في البناء ده)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
