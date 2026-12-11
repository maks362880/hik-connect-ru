#!/usr/bin/env bash
# publish_release.sh — создаёт публичный релиз v1.0 в maks362880/hik-connect-ru
# и загружает APK как asset (через GitHub REST API).
#
# Нужен токен с правом Contents: read+write на репозиторий:
#   fine-grained PAT → repository "maks362880/hik-connect-ru",
#                      Repository permissions → Contents: Read and write
#
# Использование:
#   GITHUB_TOKEN=github_pat_xxx ./publish_release.sh [путь-к-APK]
#
# Скрипт сам: сверяет размер и sha256 APK → создаёт релиз как draft →
# загружает asset → публикует релиз (draft=false) → проверяет результат.
set -euo pipefail

REPO_OWNER="maks362880"
REPO_NAME="hik-connect-ru"
TAG="v1.0"
TITLE="Hik-Connect RU 7.0.221.1120 (arm64) — русский клиент Hikvision"
EXPECT_SHA="142fa7e6b7e96c63a10c598d4f19cd9f228175263f33e46b3568ec6025a9d87d"
EXPECT_SIZE=338333293
API="https://api.github.com"
UPLOADS="https://uploads.github.com"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APK="${1:-/workspace/MiniMax/Hik-Connect-RU-7.0.221-arm64.apk}"

# --- текст релиза: рядом со скриптом, в родительской папке или встроенный ---
BODY_FILE=""
for cand in "$SCRIPT_DIR/../RELEASE-BODY-v1.0.md" "$SCRIPT_DIR/RELEASE-BODY-v1.0.md" "/workspace/work/RELEASE-BODY-v1.0.md"; do
  [ -f "$cand" ] && { BODY_FILE="$cand"; break; }
done
if [ -z "$BODY_FILE" ]; then
  BODY_FILE="$(mktemp -t release-body-XXXXXX.md)"
  cat > "$BODY_FILE" <<'BODY_EOF'
## Hik-Connect RU 7.0.221.1120 (arm64) — русский клиент Hikvision

Официальная база com.connect.enduser 7.0.221.1120, пересобранная с русским языком по умолчанию.

- 19 496 из 20 122 строк переведено на русский (4 строки пропущены из-за несовпадения %s-плейсхолдеров, 626 остались английскими);
- добавлены values-ru и values-ru-rRU + 105 native-библиотек arm64 из официального сплита — файл самодостаточный;
- подписан отдельным ключом (v2 + v3);
- состав идентичен оригиналу: 10 532 res, 4 852 assets, 34 dex;
- сборка arm64-v8a, minSdk 26.

Установка:
1. Удалите официальный Hik-Connect — подписи разные, Android не даст обновить поверх.
2. Установите Hik-Connect-RU-7.0.221-arm64.apk.
3. Аккаунт на hik-connect.com, область — Россия.
4. На камере: «Настройка сети → Расширенные настройки → Платформенный доступ»: включить, режим Hik-Connect (не EZVIZ), адрес litedev.hik-connectru.com, код верификации с наклейки.
5. В приложении: «Добавить по коду верификации».

Проверка целостности:
sha256sum Hik-Connect-RU-7.0.221-arm64.apk
142fa7e6b7e96c63a10c598d4f19cd9f228175263f33e46b3568ec6025a9d87d

Документация и скрипты — в репозитории: README.md, guide.md, guide-install.md, guide-cloud.md, guide-region.md, tools/.
BODY_EOF
fi

: "${GITHUB_TOKEN:?задайте GITHUB_TOKEN (fine-grained PAT с Contents: read+write)}"
[ -f "$APK" ] || { echo "нет файла APK: $APK"; exit 1; }

echo "==> проверка APK"
actual_size=$(stat -c %s "$APK" 2>/dev/null || stat -f %z "$APK")
actual_sha=$(sha256sum "$APK" | cut -d" " -f1)
echo "    size:   $actual_size (ожидается $EXPECT_SIZE)"
echo "    sha256: $actual_sha"
[ "$actual_size" = "$EXPECT_SIZE" ] || { echo "РАЗМЕР НЕ СОВПАДАЕТ — не загружаю"; exit 1; }
[ "$actual_sha" = "$EXPECT_SHA" ] || { echo "SHA256 НЕ СОВПАДАЕТ — не загружаю"; exit 1; }

AUTH=(-H "Authorization: Bearer ${GITHUB_TOKEN}" -H "Accept: application/vnd.github+json" -H "X-GitHub-Api-Version: 2022-11-28")

echo "==> шаг 1: POST /releases (draft=true)"
code=$(curl -sS -o /tmp/rel_create.json -w '%{http_code}' -X POST "${AUTH[@]}" \
  "${API}/repos/${REPO_OWNER}/${REPO_NAME}/releases" \
  -H "Content-Type: application/json" \
  --data-binary "$(python3 -c "
import json,sys
body=open(sys.argv[1],encoding='utf-8').read()
print(json.dumps({'tag_name':sys.argv[2],'name':sys.argv[3],'draft':True,'prerelease':False,'body':body},ensure_ascii=False))
" "$BODY_FILE" "$TAG" "$TITLE")")
echo "    http:$code"
if [ "$code" != "201" ]; then echo "--- тело ответа ---"; tail -c 500 /tmp/rel_create.json; echo; exit 1; fi
release_id=$(python3 -c "import json;print(json.load(open('/tmp/rel_create.json'))['id'])")
echo "    release_id=$release_id"

echo "==> шаг 2: POST /releases/$release_id/assets (338 МБ)"
code=$(curl -sS -o /tmp/asset.json -w '%{http_code}' -X POST \
  -H "Authorization: Bearer ${GITHUB_TOKEN}" -H "Content-Type: application/octet-stream" \
  --data-binary "@$APK" --max-time 3600 \
  "${UPLOADS}/repos/${REPO_OWNER}/${REPO_NAME}/releases/${release_id}/assets?name=Hik-Connect-RU-7.0.221-arm64.apk")
echo "    http:$code"
if [ "$code" != "201" ]; then echo "--- тело ответа ---"; tail -c 500 /tmp/asset.json; echo; echo "релиз остаётся draft"; exit 1; fi
python3 -c "
import json;d=json.load(open('/tmp/asset.json'))
print('    asset:',d['name'],'| size:',d['size'],'| state:',d['state'],'| digest:',d.get('digest'))
print('    browser_download_url:',d['browser_download_url'])
"

echo "==> шаг 3: PATCH /releases/$release_id (draft=false)"
code=$(curl -sS -o /tmp/rel_patch.json -w '%{http_code}' -X PATCH "${AUTH[@]}" \
  -H "Content-Type: application/json" \
  "${API}/repos/${REPO_OWNER}/${REPO_NAME}/releases/${release_id}" -d '{"draft":false}')
echo "    http:$code"
if [ "$code" != "200" ]; then echo "--- тело ответа ---"; tail -c 500 /tmp/rel_patch.json; echo; exit 1; fi
python3 -c "import json;d=json.load(open('/tmp/rel_patch.json'));print('    html_url:',d['html_url']);print('    tag:',d['tag_name'],'| draft:',d['draft'])"

echo "==> проверка"
curl -sS "${AUTH[@]}" "${API}/repos/${REPO_OWNER}/${REPO_NAME}/releases" -o /tmp/rels.json
python3 -c "
import json
for r in json.load(open('/tmp/rels.json')):
    print('   ',r['tag_name'],'| draft:',r['draft'],'| url:',r['html_url'])
    for a in r['assets']:
        print('        asset:',a['name'],'| size:',a['size'],'| state:',a['state'],'|',a.get('digest'))
"
