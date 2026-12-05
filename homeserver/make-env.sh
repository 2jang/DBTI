#!/usr/bin/env bash
# 홈서버에서 한 번 실행해 .env.homeserver 를 만든다.
# 이미 있으면 그대로 둔다. 값은 화면에 출력하지 않는다.
#
# 이 앱은 DB 를 쓰지 않고, 챗봇의 OpenRouter 키는 홈서버 공용 파일(../_infra/secrets/llm.env)에서 읽는다.
# 그래서 항목 없이 설명만 든 파일을 만든다. compose.homeserver.yml 이 env_file 로 읽으므로 파일은 있어야 한다.
# 챗봇 모델이나 추론 강도를 바꾸고 싶으면 이 파일에 OPENROUTER_MODEL, OPENROUTER_REASONING_EFFORT 를 적는다.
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
  echo "# 챗봇 키는 ../_infra/secrets/llm.env 에서 읽는다. 모델을 바꿀 때만 OPENROUTER_MODEL 등을 적는다."
} > "$f"
items="$(grep -oE '^[A-Z_0-9]+' "$f" | tr '\n' ' ' || true)"
echo "$f 을(를) 만들었습니다. 항목: ${items:-없음}"
