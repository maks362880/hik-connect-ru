#!/usr/bin/env bash
# publish_release.sh — создаёт публичный релиз v1.0 и загружает APK как asset.
# Требуется токен с правами Contents:write + Releases:write на репозиторий.
#   GITHUB_TOKEN=ghp_xxx ./publish_release.sh [путь-к-APK]
set -euo pipefail

REPO_OWNER="maks362880"
REPO_NAME="hik-connect-ru"
TAG="v1.0"
TITLE="Hik-Connect RU 7.0.221.1120 (arm64) — русский клиент Hikvision"
APK="${1:-/workspace/MiniMax/Hik-Connect-RU-7.0.221-arm64.apk}"
BODY_FILE="/workspace/work/RELEASE-BODY-v1.0.md"
EXPECT_SHA="142fa7e6b7e96c63a10c598d4f19cd9f228175263f33e46b3568ec6025a9d87d"
EXPECT_SIZE=338333293

: "${GITHUB_TOKEN:?задайте GITHUB_TOKEN}"
[ -f "$APK" ] || { echo "нет файла: $APK"; exit 1; }
[ -f "$BODY_FILE" ] || { echo "нет файла: $BODY_FILE"; exit 1; }

echo "==> проверка APK"
actual_size=$(stat -c %s "$APK")
actual_sha=$(sha256sum "$APK" | cut -d" " -f1)
echo "    size: $actual_size (ожидается $EXPECT_SIZE)"
echo "    sha256: $actual_sha"
[ "$actual_size" = "$EXPECT_SIZE" ] || { echo "РАЗМЕР НЕ СОВПАДАЕТ"; exit 1; }
[ "$actual_sha" = "$EXPECT_SHA" ] || { echo "SHA256 НЕ СОВПАДАЕТ"; exit 1; }

API="https://api.github.com"
AUTH=(-H "Authorization: Bearer ${GITHUB_TOKEN}" -H "Accept: application/vnd.github+json" -H "X-GitHub-Api-Version: 2022-11-28")

echo "==> создание релиза $TAG (сначала draft)"
release_json=$(curl -fsSL -X POST "${AUTH[@]}" \
  "${API}/repos/${REPO_OWNER}/${REPO_NAME}/releases" \
  -H "Content-Type: application/json" \
  -d "$(python3 -c "
import json,sys
body=open(sys.argv[1],encoding='utf-8').read()
print(json.dumps({'tag_name':sys.argv[2],'name':sys.argv[3],'draft':True,'prerelease':False,'body':body},ensure_ascii=False))
" "$BODY_FILE" "$TAG" "$TITLE")")
release_id=$(printf '%s' "$release_json" | python3 -c "import json,sys; print(json.load(sys.stdin)['id'])")
echo "    release_id=$release_id"

echo "==> загрузка asset (338 МБ)"
curl -fsSL -X POST -H "Authorization: Bearer ${GITHUB_TOKEN}" \
  -H "Content-Type: application/octet-stream" \
  -H "Content-Length: $EXPECT_SIZE" \
  --data-binary "@$APK" \
  "https://uploads.github.com/repos/${REPO_OWNER}/${REPO_NAME}/releases/${release_id}/assets?name=Hik-Connect-RU-7.0.221-arm64.apk" \
  -o /tmp/asset.json -w '    http:%{http_code}\n'
python3 -c "import json;d=json.load(open('/tmp/asset.json'));print('    asset:',d['name'],d['size'],'digest:',d.get('digest'));print('    url:',d['browser_download_url'])"

echo "==> публикация релиза (draft=false)"
curl -fsSL -X PATCH "${AUTH[@]}" -H "Content-Type: application/json" \
  "${API}/repos/${REPO_OWNER}/${REPO_NAME}/releases/${release_id}" \
  -d '{"draft":false}' -o /tmp/rel.json -w '    http:%{http_code}\n'
python3 -c "import json;d=json.load(open('/tmp/rel.json'));print('    html_url:',d['html_url']);print('    tag:',d['tag_name'],'| draft:',d['draft'])"

echo "==> проверка"
curl -fsSL "${AUTH[@]}" "${API}/repos/${REPO_OWNER}/${REPO_NAME}/releases" -o /tmp/rels.json
python3 -c "
import json
for r in json.load(open('/tmp/rels.json')):
    print('   ', r['tag_name'], '| draft:', r['draft'], '| assets:', [(a['name'], a['size']) for a in r['assets']])
"
