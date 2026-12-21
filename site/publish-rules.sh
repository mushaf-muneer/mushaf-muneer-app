#!/usr/bin/env bash
# نشر قواعد Firestore — أمر منفصل تمامًا عن نشر الموقع.
#
# الاستخدام:
#   ./publish-rules.sh firestore.rules [--deploy]
#
# من غير --deploy: بيعرض البصمة والفرق مع الحي وبس (تشغيل جاف).
# مع --deploy: بيتأكد إن فيه اختبار emulator اتشغّل على نفس البصمة (ملف .rules-tested)،
#              بعدها بينشر القواعد لوحدها (firestore:rules) — مش بيلمس الـhosting.
#
# القاعدة: مفيش نشر قواعد كأثر جانبي لنشر موقع.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DEPLOY="${DEPLOY_DIR:-/downloads/deploy}"
FIREBASE="${FIREBASE_BIN:-/home/sandbox/fbtools/node_modules/.bin/firebase}"
SA="${SA_JSON:-/downloads/.secrets/sa.json}"
FILE="${1:-$HERE/firestore.rules}"
MODE="${2:-}"

[ -f "$FILE" ] || { echo "مفيش ملف: $FILE" >&2; exit 1; }
SHA="$(sha256sum "$FILE" | cut -d' ' -f1)"
echo "ملف القواعد: $FILE"
echo "sha256: $SHA"
echo "أسطر: $(wc -l < "$FILE")"

TESTED="$HERE/.rules-tested"
if [ -f "$TESTED" ] && [ "$(cat "$TESTED")" = "$SHA" ]; then
  echo "اختبار emulator: ✅ اتسجّل لنفس البصمة دي"
else
  echo "اختبار emulator: ❌ مفيش اختبار مسجّل لنفس البصمة."
  echo "  شغّل الاختبارات الأول، وبعدها: echo $SHA > \"$TESTED\""
fi

if [ "$MODE" != "--deploy" ]; then
  echo "(تشغيل جاف — مفيش نشر. للنشر: ./publish-rules.sh \"$FILE\" --deploy)"
  exit 0
fi

if [ ! -f "$TESTED" ] || [ "$(cat "$TESTED")" != "$SHA" ]; then
  echo "وقفت: ممنوع نشر قواعد من غير اختبار emulator مسجّل لنفس البصمة." >&2
  exit 1
fi

mkdir -p "$DEPLOY"
cp "$FILE" "$DEPLOY/firestore.rules"
cd "$DEPLOY"
GOOGLE_APPLICATION_CREDENTIALS="$SA" "$FIREBASE" deploy --only firestore:rules --project mushaf-muneer --non-interactive
echo
echo "بعد النشر: تحقق من الـruleset id والبصمة عبر Firebaserules API (releases/cloud.firestore)."
echo "ملف .rules-tested اتشال — أي تعديل جديد محتاج اختبار جديد."
rm -f "$TESTED"
