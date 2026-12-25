#!/usr/bin/env bash
# رجوع سريع لـ1.9.35 (كود 142) — سطر واحد: ./tools/rollback-1.9.35.sh
# بيعيد version.json وapp-beta وconfig/app لحالة 1.9.35 وينشر من جديد.
#
# المدخلات مالهاش اعتماد على /tmp أو /downloads:
#   - نسخة version.json القديمة محفوظة جوه السكربت نفسه (VJSON35_CONTENT).
#   - لو الـAPK المحلي مش موجود، بينزّله من release v1.9.35 على GitHub ويتحقق من الحجم والبصمة.
# الاستخدام:
#   ./tools/rollback-1.9.35.sh --dry-run   # يتأكد إن كل المدخلات متاحة، من غير أي تغيير أو نشر
#   ./tools/rollback-1.9.35.sh             # الرجوع الفعلي
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$HERE"

DRY=0
case "${1:-}" in
  --dry-run) DRY=1 ;;
  "") : ;;
  *) echo "وسيط غير معروف: $1 (المتاح: --dry-run)" >&2; exit 2 ;;
esac

APK35=/downloads/apk/mushaf-muneer-1.9.35.apk
APK35_URL=https://github.com/mushaf-muneer/mushaf-muneer-app/releases/download/v1.9.35/mushaf-muneer-1.9.35.apk
APK35_SIZE=13332958
APK35_SHA=eb39e8614754e944ba8e96f4e9a0f95fd5343d0312a111da663a60f49bb769fb
VJSON35=/tmp/version-1.9.35.json

read -r -d '' VJSON35_CONTENT <<'JSON' || true
{
  "version": "1.9.35",
  "versionCode": 142,
  "date": "2026-12-22",
  "apk": "mushaf-muneer-1.9.35.apk",
  "size": 13332958,
  "sha256": "eb39e8614754e944ba8e96f4e9a0f95fd5343d0312a111da663a60f49bb769fb",
  "url": "https://github.com/mushaf-muneer/mushaf-muneer-app/releases/download/v1.9.35/mushaf-muneer-1.9.35.apk",
  "notes": "الإصدار 1.9.35 (كود 142): إصلاح مهم — التطبيق كان بيبان مكسور على الموبايلات اللي فيها نسخة أندرويد قديمة (مسافات وأزرار لازقة وشاشات مزحلقة وشريط تنقل واخد ربع الشاشة) واتصلح بالكامل · شريط التنقل رجع لحجمه الطبيعي · إصلاح خدمة التنبيهات اللي كانت بتقفل التطبيق · إحصاءات الاستخدام بقت تتسجل صح · تصحيحات في السبحة والصدقة والاشتراك وزر الرجوع",
  "release_url": "https://github.com/mushaf-muneer/mushaf-muneer-app/releases/tag/v1.9.35",
  "mirror": ""
}
JSON

# ---------- 1) version.json القديم ----------
if [ ! -f "$VJSON35" ]; then
  echo "→ مفيش $VJSON35 — بكتبه من النسخة المحفوظة جوه السكربت"
  printf '%s\n' "$VJSON35_CONTENT" > "$VJSON35"
fi
python3 - "$VJSON35" <<'PY'
import json,sys
v=json.load(open(sys.argv[1]))
assert v['version']=='1.9.35' and v['versionCode']==142, v
print('  version.json للرجوع: %s / %s ✓' % (v['version'], v['versionCode']))
PY

# ---------- 2) الـAPK ----------
TMP_APK=""
if [ -f "$APK35" ]; then
  SRC="$APK35"
elif [ "$DRY" = "1" ]; then
  echo "→ مفيش APK محلي — بنزّله للتجربة في /tmp بس (مش بنكتب في /downloads)"
  TMP_APK="$(mktemp /tmp/apk35-dryrun.XXXXXX.apk)"
  curl -fsSL --retry 3 -o "$TMP_APK" "$APK35_URL"
  SRC="$TMP_APK"
else
  echo "→ مفيش APK محلي — بنزّله من release v1.9.35"
  mkdir -p "$(dirname "$APK35")"
  curl -fsSL --retry 3 -o "$APK35.part" "$APK35_URL"
  mv "$APK35.part" "$APK35"
  SRC="$APK35"
fi

SZ=$(stat -c%s "$SRC")
SHA=$(sha256sum "$SRC" | cut -d' ' -f1)
if [ "$SZ" != "$APK35_SIZE" ] || [ "$SHA" != "$APK35_SHA" ]; then
  echo "✗ الـAPK مش مطابق: حجم $SZ (المتوقع $APK35_SIZE) · بصمة $SHA (المتوقعة $APK35_SHA)" >&2
  [ -n "$TMP_APK" ] && rm -f "$TMP_APK"
  exit 1
fi
echo "  APK 1.9.35: $SZ بايت · ${SHA:0:16}… ✓"
[ -n "$TMP_APK" ] && rm -f "$TMP_APK"

if [ "$DRY" = "1" ]; then
  echo "✓ كل مدخلات الرجوع متاحة. مفيش أي ملف اتغيّر ومفيش نشر (dry run)."
  exit 0
fi

# ---------- 3) الرجوع الفعلي ----------
echo "→ رجوع version.json لـ1.9.35"
cp "$VJSON35" version.json
echo "→ مزامنة app-beta مع APK 1.9.35"
python3 tools/sync-app-beta.py --apk "$APK35" >/dev/null
echo "→ نشر"
ALLOW_DASHBOARD_OVERWRITE=1 ./publish.sh
echo "✓ تم الرجوع. version.json = 1.9.35 / 142"
