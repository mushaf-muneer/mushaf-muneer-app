# دليل النشر — mushaf-muneer (وكيل الموقع)

## الأماكن
- سورس الموقع: `/downloads/site/` → يتنسخ لـ`/downloads/deploy/public/` قبل كل نشر.
- مجلد النشر: `/downloads/deploy/` (فيه `firebase.json`, `firestore.rules`, `public/`).
- أمر النشر: `cd /downloads/deploy && /downloads/fbtools/node_modules/.bin/firebase deploy --only hosting --project mushaf-muneer --non-interactive`
- التوكن: توكن النشر بيتخزن في ساندبوكس الوكيل المسؤول عن الريبو والنشر بس. ممنوع يظهر مساره أو قيمته هنا، ولا في الموقع، ولا في أي رسالة بين الوكلاء.
- مستودع جيت: `/downloads/repo` (كلون من mushaf-muneer/mushaf-muneer-app، فرع main).

## 1) نشر الباندل (مجلد bundle/ + manifest.json) على main
```bash
cd /downloads/repo && git pull --ff-only
rm -rf bundle && mkdir bundle && cp -r <BUNDLE_DIR>/. bundle/
git add -A bundle && git commit -m "bundle: تحديث المحتوى" && git push origin main
# تحقق (لازم 200 ومحتوى صح):
curl -s https://raw.githubusercontent.com/mushaf-muneer/mushaf-muneer-app/main/bundle/manifest.json | head -c 500
```
raw.githubusercontent.com بيرجّع `access-control-allow-origin: *` وكاش 5 دقايق.

## 2) نشر APK جديد كـRelease
```bash
TOK="${GH_TOKEN:-$(cat "$GH_TOKEN_FILE")}"   # من بيئة الوكيل المسؤول عن النشر، مش من الريبو
sha256sum /downloads/mushaf-muneer-<VER>.apk   # سجّل الحجم والبصمة
ID=$(curl -s -X POST -H "Authorization: Bearer $TOK" -H "Accept: application/vnd.github+json" \
  https://api.github.com/repos/mushaf-muneer/mushaf-muneer-app/releases \
  -d '{"tag_name":"v<VER>","target_commitish":"main","name":"<VER>","body":"...","draft":false,"prerelease":false,"make_latest":"true"}' | jq -r .id)
curl -s -X POST -H "Authorization: Bearer $TOK" -H "Content-Type: application/vnd.android.package-archive" \
  --data-binary @/downloads/mushaf-muneer-<VER>.apk \
  "https://uploads.github.com/repos/mushaf-muneer/mushaf-muneer-app/releases/$ID/assets?name=mushaf-muneer-<VER>.apk"
# تحقق: 302→200، content-length، sha256 بعد التحميل الفعلي
curl -sIL https://github.com/mushaf-muneer/mushaf-muneer-app/releases/download/v<VER>/mushaf-muneer-<VER>.apk
curl -sL -o /tmp/x.apk https://github.com/mushaf-muneer/mushaf-muneer-app/releases/download/v<VER>/mushaf-muneer-<VER>.apk && sha256sum /tmp/x.apk
```

## 3) تحديث version.json ونشر الموقع
```bash
python3 - <<'PY'
import json
p='/downloads/deploy/public/version.json'; v=json.load(open(p))
v.update({"version":"<VER>","versionCode":<CODE>,"date":"YYYY-MM-DD",
 "apk":"mushaf-muneer-<VER>.apk","size":<BYTES>,"sha256":"<SHA>",
 "url":"https://github.com/mushaf-muneer/mushaf-muneer-app/releases/download/v<VER>/mushaf-muneer-<VER>.apk",
 "release_url":"https://github.com/mushaf-muneer/mushaf-muneer-app/releases/tag/v<VER>"})
json.dump(v,open(p,'w'),ensure_ascii=False,indent=2); open(p,'a').write("\n")
PY
cd /downloads/deploy && /downloads/fbtools/node_modules/.bin/firebase deploy --only hosting --project mushaf-muneer --non-interactive
# تحقق: كل المسارات 200 + الرئيسية و/install بيعرضوا الإصدار الجديد + زرار التحميل على جيت هاب
```
الصفحات بتقرا `version.json` وقت التشغيل، فمش محتاج تلمس HTML لما النسخة تتغير.
بعد النشر: زوّد كاش الـservice worker في `public/sw.js` (`mushaf-site-vN` → `vN+1`) لو الصفحات نفسها اتغيرت.

## 4) قواعد
- ممنوع نرفع APK على Firebase Hosting تاني (بيتحسب على حد النقل المجاني).
- ممنوع أسرار أو توكنات في الريبو أو في الموقع أو في رسائل بين الوكلاء.
- `/dashboard` و`/stats` و`/sources` مسارات ثابتة — تتأكد إنها 200 قبل أي بلاغ.
- أي رقم في `/stats` مالوش بيانات حقيقية يتكتب «مفيش بيانات لسه»، وأي قراءة فاشلة «تعذّر تحميل البيانات».
