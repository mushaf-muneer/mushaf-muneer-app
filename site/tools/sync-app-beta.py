#!/usr/bin/env python3
"""يزامن نسخة الويب /app-beta مع الـAPK نفسه.

الاستخدام:
  python3 tools/sync-app-beta.py --apk /downloads/apk/mushaf-muneer-X.Y.Z.apk
  python3 tools/sync-app-beta.py --apk ... --check   # فحص بس، من غير كتابة

ليه: /app-beta/mushaf هو نسخة ويب من assets/mushaf.html اللي جوه الـAPK.
لو اتنسخ مرة بالإيد، بيفضل يقدم عن البناء الجديد بصمت. الأمر ده بيخلي
الملف نسخة طبق الأصل من الـAPK، وpublish.sh بيرفض ينشر لو الاتنين مختلفين.
"""
import argparse, hashlib, shutil, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / 'app-beta'
TARGET = DEST / 'mushaf.html'
# مجلدات أصول بيقراها mushaf.html من نفس المسار — بتتزامن مع الـAPK
ASSET_DIRS = ['data', 'tiles', 'pages']
AUDIO_DIR = 'audio'


def sha(b):
    return hashlib.sha256(b).hexdigest()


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
        if a.check:
            return 0 if same else 1
        if not same:
            DEST.mkdir(parents=True, exist_ok=True)
            TARGET.write_bytes(data)
            print('اتكتب: %s' % TARGET)

        # الأصول: بنسخ الملفات اللي في الـAPK تحت assets/<dir>/، وبنشيل اللي مش موجود فيه
        for d in ASSET_DIRS:
            prefix = 'assets/%s/' % d
            want = {n[len(prefix):]: n for n in names if n.startswith(prefix) and not n.endswith('/')}
            outdir = DEST / d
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

        # الصوت: بيتزامن زي باقي الأصول (البناء الجديد ممكن يشيل ملفات)
        prefix = 'assets/%s/' % AUDIO_DIR
        want = {n[len(prefix):]: n for n in names if n.startswith(prefix) and not n.endswith('/')}
        outdir = DEST / AUDIO_DIR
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
        print('  %-6s %d ملف (%d اتغيّر، %d اتشال)' % (AUDIO_DIR, len(want), changed, len(extra)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
