#!/usr/bin/env bash
# نشر الموقع على Firebase Hosting — شغّله من السيرفر اللي فيه firebase-tools.
#
# حمايتان قبل أي نشر:
#   1) اللوحة (dashboard.html): لو النسخة المحلية مختلفة عن النسخة الحية، النشر بيقف.
#      السبب: اللوحة الحية فيها بانلات (الجودة، OTA، الإعدادات الافتراضية) مش موجودة في نسخة قديمة.
#      للتجاوز عن قصد: ALLOW_DASHBOARD_OVERWRITE=1 ./publish.sh
#   2) الـrules بتتنشر مع الـhosting في نفس الأمر، فمستحيل تفضل في الريبو من غير ما توصل للإنتاج.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DEPLOY="${DEPLOY_DIR:-/downloads/deploy}"
SITE_URL="${SITE_URL:-https://mushaf-muneer.web.app}"
FIREBASE="${FIREBASE_BIN:-/home/sandbox/fbtools/node_modules/.bin/firebase}"

# ---------- 0) صلاحية النشر ----------
# الـfirebase CLI بيقرا GOOGLE_APPLICATION_CREDENTIALS. من غير السطر ده كل نشر بيموت
# بـ«Failed to authenticate» بعد ما يكون جهّز مجلد النشر كله.
if [ -z "${GOOGLE_APPLICATION_CREDENTIALS:-}" ]; then
  for k in /downloads/.secrets/sa.json "$HERE/.secrets/sa.json"; do
    if [ -f "$k" ]; then export GOOGLE_APPLICATION_CREDENTIALS="$k"; break; fi
  done
fi
if [ -z "${GOOGLE_APPLICATION_CREDENTIALS:-}" ] || [ ! -f "${GOOGLE_APPLICATION_CREDENTIALS}" ]; then
  echo "وقفت النشر: مفيش ملف صلاحية (GOOGLE_APPLICATION_CREDENTIALS) للـfirebase." >&2
  echo "  حدّده: GOOGLE_APPLICATION_CREDENTIALS=/path/sa.json ./publish.sh" >&2
  exit 1
fi
echo "صلاحية النشر: $GOOGLE_APPLICATION_CREDENTIALS"

# مجلد النشر بيتبني من الأول كل مرة: ملف قديم فاضل من نشر سابق كان بيتنشر مع النسخة الجديدة
# (حصل فعلًا مع مجلد apk). الحذف هنا مقصود ومحدود على مجلد البناء ده بس.
rm -rf "$DEPLOY/public"
mkdir -p "$DEPLOY/public"

# ---------- 1) حماية اللوحة ----------
body_hash() {  # بصمة الملف بعد شيل سطر الختم (عشان الختم نفسه بيتغيّر كل نشر)
  python3 - "$1" <<'PY'
import sys, re, hashlib
text = open(sys.argv[1], encoding='utf-8').read()
text = re.sub(r'<!--\s*dashboard-stamp:.*?-->\n?', '', text, count=1)
sys.stdout.write(hashlib.sha256(text.encode('utf-8')).hexdigest())
PY
}
stamp_dashboard() {  # $1 = ملف المصدر، $2 = ملف الهدف، $3 = البصمة
  python3 - "$1" "$2" "$3" <<'PY'
import sys, re, datetime
src, dst, h = sys.argv[1], sys.argv[2], sys.argv[3]
text = open(src, encoding='utf-8').read()
ts = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
line = '<!-- dashboard-stamp: %s sha256:%s -->' % (ts, h)
pat = re.compile(r'<!--\s*dashboard-stamp:.*?-->')
if pat.search(text):
    text = pat.sub(line, text, count=1)
elif '<head>' in text:
    text = text.replace('<head>', '<head>\n' + line, 1)
else:
    text = line + '\n' + text
open(dst, 'w', encoding='utf-8').write(text)
PY
}

LOCAL_HASH="$(body_hash "$HERE/dashboard.html")"
LIVE_TMP="$(mktemp)"
trap 'rm -f "$LIVE_TMP"' EXIT
if curl -fsS -m 25 "$SITE_URL/dashboard" -o "$LIVE_TMP"; then
  LIVE_HASH="$(body_hash "$LIVE_TMP")"
  if [ "$LIVE_HASH" != "$LOCAL_HASH" ]; then
    if [ "${ALLOW_DASHBOARD_OVERWRITE:-0}" != "1" ]; then
      echo "وقفت النشر: اللوحة المحلية مختلفة عن الحية." >&2
      echo "  الحية  sha256: $LIVE_HASH" >&2
      echo "  المحلية sha256: $LOCAL_HASH" >&2
      echo "  اسحب الحية الأول: curl -fsS $SITE_URL/dashboard -o site/dashboard.html" >&2
      echo "  أو تجاوز عن قصد: ALLOW_DASHBOARD_OVERWRITE=1" >&2
      exit 1
    fi
    echo "تحذير: بنستبدل لوحة حية مختلفة (ALLOW_DASHBOARD_OVERWRITE=1)." >&2
  fi
else
  echo "وقفت النشر: مقدرتش أقرأ اللوحة الحية من $SITE_URL/dashboard." >&2
  echo "  لو الموقع لسه مش منشور أصلًا: ALLOW_DASHBOARD_OVERWRITE=1" >&2
  [ "${ALLOW_DASHBOARD_OVERWRITE:-0}" = "1" ] || exit 1
fi

# ---------- 1.b) حماية النسخة ----------
# version.json عمره ما ينزل لورا: لو الـversionCode المحلي أقل من الحي، النشر بيقف.
# (ده بالظبط اللي رجّع الموقع من 1.2.1/34 لـ1.1.1/32 مرة واحدة.)
ver_code() {
  python3 - "$1" <<'PY'
import sys, json, urllib.request
src = sys.argv[1]
try:
    if src.startswith('http'):
        data = urllib.request.urlopen(src, timeout=25).read().decode('utf-8')
    else:
        data = open(src, encoding='utf-8').read()
    print(int(json.loads(data).get('versionCode', -1)))
except Exception:
    print(-1)
PY
}
LOCAL_CODE="$(ver_code "$HERE/version.json")"
LIVE_CODE="$(ver_code "$SITE_URL/version.json?cb=$(date +%s)")"
if [ "$LIVE_CODE" = "-1" ]; then
  echo "وقفت النشر: مقدرتش أقرا versionCode من النسخة الحية." >&2
  echo "  لو الموقع لسه مش منشور أصلًا: ALLOW_VERSION_ROLLBACK=1" >&2
  [ "${ALLOW_VERSION_ROLLBACK:-0}" = "1" ] || exit 1
elif [ "$LOCAL_CODE" = "-1" ]; then
  echo "وقفت النشر: version.json المحلي مش JSON صالح." >&2
  exit 1
elif [ "$LOCAL_CODE" -lt "$LIVE_CODE" ]; then
  if [ "${ALLOW_VERSION_ROLLBACK:-0}" != "1" ]; then
    echo "وقفت النشر: version.json المحلي أقدم من الحي — ده رجوع لورا." >&2
    echo "  الحي  versionCode: $LIVE_CODE" >&2
    echo "  المحلي versionCode: $LOCAL_CODE" >&2
    echo "  اسحب الحي الأول: curl -fsS $SITE_URL/version.json -o site/version.json" >&2
    echo "  أو تجاوز عن قصد: ALLOW_VERSION_ROLLBACK=1" >&2
    exit 1
  fi
  echo "تحذير: بننشر نسخة أقدم من الحي (ALLOW_VERSION_ROLLBACK=1)." >&2
fi
echo "version.json: محلي $LOCAL_CODE · حي $LIVE_CODE"

# ---------- 1.c) حارس اتساق version.json ----------
# الروابط بتتولّد من رقم النسخة نفسه. مرة اتنشرت الصفحة وrelease_url لسه على تاج v1.6.6،
# فأي حد يدوس «صفحة الإصدار» كان بيوصل لصفحة قديمة. الحارس ده يوقف النشر لو اختلفوا.
python3 - "$HERE/version.json" <<'PYVER' || { echo "وقفت النشر: روابط version.json مش متسقة مع رقم النسخة." >&2; exit 1; }
import json, sys
v = json.load(open(sys.argv[1], encoding='utf-8'))
ver, apk = v.get('version'), v.get('apk') or ''
url, rel = v.get('url') or '', v.get('release_url') or ''
bad = []
if not ver:
    bad.append('version فاضي')
else:
    if apk != 'mushaf-muneer-%s.apk' % ver:
        bad.append('apk=%r (المتوقع mushaf-muneer-%s.apk)' % (apk, ver))
    if not url.endswith('/releases/download/v%s/%s' % (ver, apk)):
        bad.append('url=%r (المتوقع ينتهي بـ/releases/download/v%s/%s)' % (url, ver, apk))
    base = url.split('/releases/')[0] if '/releases/' in url else ''
    want = (base + '/releases/tag/v' + ver) if base else ''
    if rel != want:
        bad.append('release_url=%r (المتوقع %r)' % (rel, want))
if bad:
    for b in bad:
        print('  ✗ ' + b, file=sys.stderr)
    sys.exit(1)
print('version.json متسق: %s · %s · %s' % (ver, apk, rel))
PYVER

# ---------- 1.5) حارس صفحة المصادر ----------
# الصفحة بتتولّد من data/sources-audio.json، ولازم تطابقه قبل أي نشر.
if [ -f "$HERE/tools/build-sources.py" ]; then
  python3 "$HERE/tools/build-sources.py" --check || {
    echo "وقفت النشر: sources.html مش مطابقة لـdata/sources-audio.json." >&2
    echo "  شغّل: python3 tools/build-sources.py" >&2
    exit 1
  }
  # فحص إجباري: صفحة المصادر + نسخة الويب /app-beta + حجم/بصمة الـAPK — كلهم مقابل نفس البناء.
  # بنجيب الـAPK من VERIFY_APK، أو باسمه في version.json، أو أحدث APK في /downloads/apk.
  APK_PATH="${VERIFY_APK:-}"
  if [ -z "$APK_PATH" ]; then
    APK_NAME="$(python3 -c "import json;print(json.load(open('$HERE/version.json')).get('apk') or '')" 2>/dev/null || true)"
    for cand in "${APK_NAME:+$HERE/$APK_NAME}" "${APK_NAME:+/downloads/apk/$APK_NAME}" \
                "${APK_NAME:+/downloads/$APK_NAME}" "${APK_NAME:+/tmp/$APK_NAME}"; do
      if [ -n "$cand" ] && [ -f "$cand" ]; then APK_PATH="$cand"; break; fi
    done
  fi
  if [ -z "$APK_PATH" ] || [ ! -f "$APK_PATH" ]; then
    APK_PATH="$(ls -t /downloads/apk/*.apk 2>/dev/null | head -1 || true)"
  fi
  if [ -z "$APK_PATH" ] || [ ! -f "$APK_PATH" ]; then
    echo "تحذير: مفيش APK متاح — فحوص البناء (المصادر + app-beta + الحجم/البصمة) اتخطّت."
  else
    echo "التحقق من البناء: $APK_PATH"
    python3 "$HERE/tools/build-sources.py" --verify-apk "$APK_PATH" || {
      echo "وقفت النشر: قائمة الصوت مش مطابقة للبناء $APK_PATH." >&2
      exit 1
    }
    # نسخة الويب /app-beta لازم تكون نفس mushaf.html اللي جوه الـAPK — مفيش نسختين.
    python3 "$HERE/tools/sync-app-beta.py" --apk "$APK_PATH" --check || {
      echo "وقفت النشر: app-beta/mushaf.html مش مطابق لـ assets/mushaf.html في $APK_PATH." >&2
      echo "  زامنه: python3 tools/sync-app-beta.py --apk $APK_PATH" >&2
      exit 1
    }
    # حارس إضافي: البناء لازم يطابق اللي في version.json (الحجم والبصمة) لما يكون فيه نشر معلن.
    python3 - "$APK_PATH" "$HERE/version.json" <<'PY' || exit 1
import hashlib, json, os, sys
apk, vj = sys.argv[1], sys.argv[2]
v = json.load(open(vj))
size = os.path.getsize(apk)
if v.get('size') and size != v['size']:
    print('وقفت النشر: حجم الـAPK %d مش مطابق لـversion.json (%d).' % (size, v['size']), file=sys.stderr)
    sys.exit(1)
if v.get('sha256'):
    h = hashlib.sha256(open(apk, 'rb').read()).hexdigest()
    if h != v['sha256']:
        print('وقفت النشر: بصمة الـAPK مش مطابقة لـversion.json.', file=sys.stderr)
        print('  في version.json: %s' % v['sha256'], file=sys.stderr)
        print('  في الملف:        %s' % h, file=sys.stderr)
        sys.exit(1)
print('الـAPK مطابق لـversion.json: %d بايت · sha256 %s' % (size, (v.get('sha256') or '—')[:16]))
PY
    # حارس النسخة الحقيقية: الرقم اللي جوّه الـAPK نفسه لازم يطابق version.json.
    # الاسم على الملف مش دليل — حصل إن ملف اتسمّى 1.9.96-vc203 وكان جوّاه 1.9.89/196.
    if [ -f "$HERE/tools/apk-version.py" ]; then
      VJ_CODE="$(python3 -c "import json;print(json.load(open('$HERE/version.json')).get('versionCode'))")"
      VJ_NAME="$(python3 -c "import json;print(json.load(open('$HERE/version.json')).get('version'))")"
      if [ -z "$VJ_CODE" ] || [ "$VJ_CODE" = "None" ]; then
        echo "وقفت النشر: version.json مفيهوش versionCode — مقدرش أتحقق من الـAPK." >&2
        exit 1
      fi
      python3 "$HERE/tools/apk-version.py" "$APK_PATH" --expect-code "$VJ_CODE" --expect-name "$VJ_NAME" || {
        echo "وقفت النشر: رقم النسخة جوّه الـAPK مش مطابق لـversion.json." >&2
        echo "  الاسم على الملف مش دليل — المطلوب versionCode=$VJ_CODE وversion=$VJ_NAME." >&2
        exit 1
      }
    fi
  fi
fi

# ---------- 1.3.b) نسخة الويب /app-beta لازم تكون موجودة ----------
# لو المجلد ناقص، النشر بيمسح /app-beta من اللايف بصمت (cp بيتخطى المجلد الغايب).
if [ ! -f "$HERE/app-beta/mushaf.html" ]; then
  echo "وقفت النشر: app-beta/mushaf.html مش موجود — النشر ده كان هيشيل /app-beta من اللايف." >&2
  echo "  ولّده من نفس الحزمة: python3 tools/sync-app-beta.py --apk /downloads/apk/mushaf-muneer-<version>.apk" >&2
  exit 1
fi

# ---------- 1.3.c) كل ملف بيطلبه app-beta/mushaf لازم يكون موجود ----------
# من vc109 الخطوط بقت ملفات (url(fonts/...)) بدل base64 جوه الـHTML. لو ملف ناقص،
# المتصفح بيرجع لخط النظام بصمت — الصفحة بتفتح وتبان «شغالة» والخط مش هو.
python3 - "$HERE/app-beta" <<'PYURL' || { echo "وقفت النشر: app-beta/mushaf بيطلب ملف مش موجود." >&2; exit 1; }
import os, re, sys
root = sys.argv[1]
html = os.path.join(root, 'mushaf.html')
text = open(html, encoding='utf-8', errors='replace').read()
refs = re.findall(r"url\(\s*['\"]?([^)'\"]+)['\"]?\s*\)", text)
local = []
for r in refs:
    r = r.strip()
    if not r or r.startswith(('data:', 'http://', 'https://', '//', 'blob:', '#')):
        continue
    r = r.split('?')[0].split('#')[0]
    local.append(r)
missing = []
for r in sorted(set(local)):
    path = os.path.normpath(os.path.join(root, r))
    if not os.path.isfile(path):
        missing.append(r)
print('مراجع محلية في app-beta/mushaf: %d (فريدة: %d)' % (len(local), len(set(local))))
if missing:
    for m in missing[:15]:
        print('  ✗ مش موجود: %s' % m, file=sys.stderr)
    sys.exit(1)
print('كل المراجع المحلية موجودة ✓')
PYURL

# ---------- 1.4) النسخة: config/app يتبع version.json (مصدر واحد) ----------
# التطبيق بيقرا النسخة من مكانين: version.json (شاشة التحديث) وconfig/app.latest_version_code
# (شارة «فيه تحديث»). لو اختلفوا، الشارة بتوعد بحاجة والشاشة بتقول إنت على الأحدث.
if [ -f "$HERE/tools/sync-config-version.py" ]; then
  # في DRY_RUN بنتحقق بس من غير ما نكتب في Firestore — عشان التجربة ما تغيّرش اللايف.
  if [ "${DRY_RUN:-0}" = "1" ]; then SYNC_ARGS="--check"; else SYNC_ARGS=""; fi
  python3 "$HERE/tools/sync-config-version.py" $SYNC_ARGS || {
    echo "وقفت النشر: config/app.latest_version_code مش مطابق لـversion.json.versionCode." >&2
    echo "  صلّح الرقم أو شغّل: python3 tools/sync-config-version.py" >&2
    exit 1
  }
fi

# ---------- 1.5) فحص صياغة الـJS قبل أي نشر ----------
# مرة نشرت لوحة فيها غلطة syntax وفضلت لايف ٢٩ ثانية. الفحص ده بيمنع تكرارها.
if command -v node >/dev/null 2>&1; then
  python3 - "$HERE" <<'PYJS' || { echo "وقفت النشر: فيه غلطة صياغة في JavaScript." >&2; exit 1; }
import re, subprocess, sys, tempfile, pathlib
root = pathlib.Path(sys.argv[1])
bad = 0
for js in list(root.glob('assets/*.js')) + [root/'sw.js']:
    if not js.is_file(): continue
    r = subprocess.run(['node','--check',str(js)], capture_output=True, text=True)
    if r.returncode:
        bad += 1; print('  ✗ %s\n%s' % (js.name, r.stderr.strip()[:400]), file=sys.stderr)
for page in root.glob('*.html'):
    s = page.read_text(encoding='utf-8', errors='replace')
    for i, block in enumerate(re.findall(r'<script(?![^>]*\ssrc=)[^>]*>(.*?)</script>', s, re.S)):
        if not block.strip(): continue
        with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False, encoding='utf-8') as f:
            f.write(block); tmp = f.name
        r = subprocess.run(['node','--check',tmp], capture_output=True, text=True)
        if r.returncode:
            bad += 1; print('  ✗ %s (script #%d)\n%s' % (page.name, i+1, r.stderr.strip()[:400]), file=sys.stderr)
print('فحص JS: %s' % ('تمام' if not bad else ('%d ملف فيه غلطة' % bad)))
sys.exit(1 if bad else 0)
PYJS
else
  echo "تحذير: node مش موجود — فحص صياغة الـJS اتخطّى."
fi

# ---------- 1.9) PRECACHE في sw.js من نفس أرقام ?v= اللي في الصفحات ----------
if [ -f "$HERE/tools/build-sw.py" ]; then
  python3 "$HERE/tools/build-sw.py" || { echo "وقفت النشر: sw.js مش متزامن مع أرقام ?v= في الصفحات." >&2; exit 1; }
fi

# ---------- 2) نسخ الملفات ----------
cp -r "$HERE"/*.html "$HERE"/assets "$HERE"/sw.js "$HERE"/manifest.webmanifest "$HERE"/version.json "$HERE"/favicon.ico "$DEPLOY/public/"
# طابع وقت البناء: الصفحة بتقراه وتعرض «آخر تحديث للموقع» من غير رقم مكتوب بالإيد.
python3 - "$DEPLOY/public/build.json" <<'PYBUILD'
import json, sys, datetime
json.dump({"built_at": datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')},
          open(sys.argv[1], 'w'), ensure_ascii=False)
PYBUILD
echo "build.json: $(cat "$DEPLOY/public/build.json")"
# ختم الصفحات: أرقام النسخة والتواريخ تتكتب في الـHTML وقت النشر (مش بالجافاسكريبت)
if [ -f "$HERE/tools/stamp-pages.py" ]; then
  python3 "$HERE/tools/stamp-pages.py" "$DEPLOY/public" || {
    echo "وقفت النشر: توكنات النسخة في الصفحات ماتختمتش." >&2
    exit 1
  }
  if grep -rl '{{' "$DEPLOY/public"/*.html >/dev/null 2>&1; then
    echo "وقفت النشر: لسه فيه توكنات {{ }} في صفحات النشر." >&2
    grep -rn '{{' "$DEPLOY/public"/*.html | head -5 >&2
    exit 1
  fi
fi
# حزمة الواجهة (OTA): لازم تتنقل مع كل نشر، وإلا /app/** بتتمسح من الـHosting
if [ -d "$HERE/app" ]; then cp -r "$HERE"/app "$DEPLOY/public/"; fi
# نسخة الويب من التطبيق (تجربة على مسار غير مفهرس). بتتنقل زي ما هي، والأصول جوّاها.
if [ -d "$HERE/app-beta" ]; then cp -r "$HERE"/app-beta "$DEPLOY/public/"; echo "app-beta: $(find "$HERE/app-beta" -type f | wc -l) ملف، $(du -sh "$HERE/app-beta" | cut -f1)"; fi
# ملفات APK اللي بنوزّعها من الموقع نفسه (/download/ مستثنى من كاش الـservice worker)
if [ -d "$HERE/download" ]; then
  mkdir -p "$DEPLOY/public/download"
  cp -r "$HERE"/download/* "$DEPLOY/public/download/"
  echo "download: $(find "$DEPLOY/public/download" -type f | wc -l) ملف، $(du -sh "$DEPLOY/public/download" | cut -f1)"
fi
# الأذان: ملفات الصوت + المانيفست. manifest-b.json احتياطي في الريبو ومش بيتنشر.
if [ -d "$HERE/audio" ]; then
  cp -r "$HERE"/audio "$DEPLOY/public/"
  rm -f "$DEPLOY/public/audio/adhan/manifest-b.json"
  echo "أذان: $(find "$HERE/audio" -type f | wc -l) ملف في الريبو → $(find "$DEPLOY/public/audio" -type f | wc -l) في الناتج (بدون manifest-b.json)"
fi
if [ -d "$HERE/data" ]; then mkdir -p "$DEPLOY/public/data"; cp -r "$HERE"/data/* "$DEPLOY/public/data/"; fi
# صفحات المصحف المولّدة (604 صفحة): ثابتة للأبد، فبتتنقل زي ما هي مع كل نشر
if [ -d "$HERE/pages" ]; then
  mkdir -p "$DEPLOY/public/pages"
  cp -r "$HERE"/pages/* "$DEPLOY/public/pages/"
  echo "صفحات: $(find "$HERE/pages" -type f | wc -l) ملف في الريبو → $(find "$DEPLOY/public/pages" -type f | wc -l) في مجلد النشر"
else
  echo "صفحات: مفيش مجلد pages/ في الريبو — مفيش حاجة تتنقل."
fi
# مستند الإعدادات الافتراضية البعيدة (لو موجود في الريبو)
if [ -f "$HERE/app/defaults.json" ]; then cp "$HERE"/app/defaults.json "$DEPLOY/public/app/" 2>/dev/null || true; fi
# ملاحظة: firestore.rules **مش** بتتنقل ولا بتتنشر من هنا. القواعد بتتنشر بأمر منفصل
# (publish-rules.sh) بعد اختبارها على الـemulator — عشان نشر الموقع ما يرجّعش قواعد قديمة بصمت.
cp "$HERE/firebase.json" "$DEPLOY/"

# ---------- 2.b) تقرير اللي هيتغيّر قبل النشر ----------
# كل ملف هيتغيّر على الموقع، بسطر واحد لكل ملف — عشان اللي بينشر يشوف النشر بيعمل إيه قبل ما يحصل.
# ---------- 1.95) كل أصل بيطلبه app-beta/mushaf لازم يكون موجود في النشر ----------
# مجلد ناقص = صفحة مكسورة على الموقع. حصل فعلًا مع hadith/: أربع ملفات كانت 404
# وكارت «حديث اليوم» طلع فاضي، لأن مجلد الأصول ما كانش بيتنسخ.
if [ -f "$DEPLOY/public/app-beta/mushaf.html" ]; then
  python3 - "$DEPLOY/public/app-beta" <<'PYASSETS' || exit 1
import os, re, sys
base = sys.argv[1]
html = open(os.path.join(base, 'mushaf.html'), encoding='utf-8', errors='replace').read()
# نشيل التعليقات قبل الفحص: فيه مسارات مكتوبة في تعليقات (assets/audio/...) مش طلبات حقيقية
html = re.sub(r'<!--.*?-->', '', html, flags=re.S)
html = re.sub(r'/\*.*?\*/', '', html, flags=re.S)
html = '\n'.join(l for l in html.splitlines() if not l.strip().startswith('//'))
refs = set(re.findall(r"['\"(]([A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+\.(?:js|json|gz|webp|txt|mp3|woff2|css))['\")]", html))
missing = sorted(r for r in refs if not os.path.isfile(os.path.join(base, r)))
required = ['hadith', 'audio', 'data', 'tiles']
empty = [d for d in required if not os.path.isdir(os.path.join(base, d)) or not os.listdir(os.path.join(base, d))]
if missing:
    print('وقفت النشر: %d أصل بيطلبه app-beta/mushaf مش موجود في النشر:' % len(missing), file=sys.stderr)
    for m in missing[:20]:
        print('  ✗ app-beta/' + m, file=sys.stderr)
if empty:
    print('وقفت النشر: مجلدات مطلوبة فاضية أو ناقصة في app-beta: %s' % ', '.join(empty), file=sys.stderr)
print('أصول app-beta: %d مرجع نسبي · %s' % (len(refs), 'كلهم موجودين ✓' if not (missing or empty) else 'فيه نواقص ✗'))
sys.exit(1 if (missing or empty) else 0)
PYASSETS
fi

if [ -f "$HERE/deploy_diff.py" ]; then
  python3 "$HERE/deploy_diff.py" "$DEPLOY/public" "$SITE_URL" || true
else
  echo "تحذير: deploy_diff.py مش موجود — مفيش تقرير تغييرات قبل النشر." >&2
fi

# ---------- 2.c) وضع التجربة: بيقف هنا قبل النشر ----------
if [ "${DRY_RUN:-0}" = "1" ]; then
  echo "DRY RUN — مفيش نشر. مجلد النشر: $DEPLOY/public"
  echo "إجمالي الملفات في مجلد النشر: $(find "$DEPLOY/public" -type f | wc -l)"
  if [ -d "$DEPLOY/public/pages" ]; then
    echo "ملفات تحت pages/: $(find "$DEPLOY/public/pages" -type f | wc -l)"
    echo "أول 5: $(find "$DEPLOY/public/pages" -type f | head -5 | xargs -n1 basename 2>/dev/null | tr '\n' ' ')"
  else
    echo "ملفات تحت pages/: 0 (المجلد مش موجود في الناتج)"
  fi
  exit 0
fi

# ---------- 3) النشر ----------
cd "$DEPLOY"
"$FIREBASE" deploy --only hosting --project mushaf-muneer --non-interactive
echo "OK — تحقق من / و/install و/privacy و/sources و/stats و/dashboard إنهم 200"
echo "ملاحظة: الـrules ما اتنشرتش في الأمر ده. لنشرها: ./publish-rules.sh <ملف> بعد اختبارها على الـemulator."
[ -f "$HERE/firestore.rules" ] && echo "sha256 لقواعد الريبو (للمرجع بس): $(sha256sum "$HERE/firestore.rules" | cut -d" " -f1)"
