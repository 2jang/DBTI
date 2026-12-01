#!/usr/bin/env bash
# 홈서버에서 한 번 실행해 .env.homeserver 를 만든다.
# 이미 있으면 그대로 둔다. 값은 화면에 출력하지 않는다.
#
# 이 앱은 환경 변수를 읽지 않는다(DB, 외부 API 키 없음). 그래서 항목 없이 설명만 든 파일을 만든다.
# compose.homeserver.yml 이 env_file 로 읽으므로 파일은 있어야 한다.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
f=.env.homeserver
if [ -f "$f" ]; then
  echo "$f 이(가) 이미 있어 그대로 둡니다."
  exit 0
fi
umask 077
{
  echo "# 홈서버 전용 설정. 저장소에 올리지 않는다."
  echo "# 지금은 앱이 읽는 환경 변수가 없어 항목이 없다. 설정이 생기면 여기에 적는다."
} > "$f"
items="$(grep -oE '^[A-Z_0-9]+' "$f" | tr '\n' ' ' || true)"
echo "$f 을(를) 만들었습니다. 항목: ${items:-없음}"
