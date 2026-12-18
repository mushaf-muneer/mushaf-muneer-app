#!/usr/bin/env bash
# نشر الموقع على Firebase Hosting — شغّله من السيرفر اللي فيه firebase-tools.
#
# حمايتان قبل أي نشر:
#   1) اللوحة (dashboard.html): لو النسخة المحلية مختلفة عن النسخة الحية، النشر بيقف.
#      السبب: اللوحة الحية فيها بانلات (الجودة، OTA، الإعدادات الافتراضية) مش موجودة في نسخة قديمة.
#      للتجاوز عن قصد: ALLOW_DASHBOARD_OVERWRITE=1 ./publish.sh
#   2) قواعد Firestore (firestore.rules) **مش** بتتنشر من هنا خالص. القواعد أرتيفاكت محكوم:
#      بتتغيّر عن طريق وكيل الموقع، بتتجرّب على الإيميوليتور، وبتتنشر لوحدها. السبب إن ربط نشر
#      الـhosting بالقواعد خلّى تعديل أمني يرجع لورا جوه كوميت عادي. لو الملف موجود في الشجرة،
#      السكربت بيقول كده وبيقف عنده: مش بينشره ومش بيلمسه.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DEPLOY="${DEPLOY_DIR:-/downloads/deploy}"
SITE_URL="${SITE_URL:-https://mushaf-muneer.web.app}"
FIREBASE="${FIREBASE_BIN:-/home/sandbox/fbtools/node_modules/.bin/firebase}"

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

# ---------- 2) نسخ الملفات ----------
cp -r "$HERE"/*.html "$HERE"/assets "$HERE"/sw.js "$HERE"/manifest.webmanifest "$HERE"/version.json "$DEPLOY/public/"
# حزمة الواجهة (OTA): لازم تتنقل مع كل نشر، وإلا /app/** بتتمسح من الـHosting
if [ -d "$HERE/app" ]; then cp -r "$HERE"/app "$DEPLOY/public/"; fi
# مستند الإعدادات الافتراضية البعيدة (لو موجود في الريبو)
if [ -f "$HERE/app/defaults.json" ]; then cp "$HERE"/app/defaults.json "$DEPLOY/public/app/" 2>/dev/null || true; fi
cp "$HERE/firebase.json" "$DEPLOY/"
# القواعد مش بتتنقل ولا بتتنشر من هنا. لو موجودة، بنقول بصمتها وبنسيبها في حالها.
if [ -f "$HERE/firestore.rules" ]; then
  RULES_SHA="$(sha256sum "$HERE/firestore.rules" | cut -d' ' -f1)"
  echo "ملاحظة: فيه firestore.rules في الشجرة (sha256: $RULES_SHA)." >&2
  echo "  النشر ده مش هينشره ومش هيلمسه — القواعد بتتنشر لوحدها عن طريق وكيل الموقع." >&2
fi

# اللوحة بتتنشر بختم جديد (نفس البصمة، وقت جديد) — وفي الريبو كمان عشان يفضلوا متطابقين
stamp_dashboard "$HERE/dashboard.html" "$DEPLOY/public/dashboard.html" "$LOCAL_HASH"
stamp_dashboard "$HERE/dashboard.html" "$HERE/dashboard.html" "$LOCAL_HASH"

# ---------- 2.b) تقرير اللي هيتغيّر قبل النشر ----------
# كل ملف هيتغيّر على الموقع، بسطر واحد لكل ملف — عشان اللي بينشر يشوف النشر بيعمل إيه قبل ما يحصل.
if [ -f "$HERE/deploy_diff.py" ]; then
  python3 "$HERE/deploy_diff.py" "$DEPLOY/public" "$SITE_URL" || true
else
  echo "تحذير: deploy_diff.py مش موجود — مفيش تقرير تغييرات قبل النشر." >&2
fi

# ---------- 3) النشر ----------
cd "$DEPLOY"
"$FIREBASE" deploy --only hosting --project mushaf-muneer --non-interactive
echo "OK — تحقق من / و/install و/privacy و/sources و/stats و/dashboard إنهم 200"
echo "OK — الـhosting اتنشر لوحده. القواعد (firestore:rules) ما اتنشرتش من هنا — شوف الإصدار الحالي في Firebase rules releases."
