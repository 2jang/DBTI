"""DBTI 웹 서버.

- GET  /              반려견 성향(DBTI) 검사와 MBTI 강아지 추천 챗봇이 있는 화면
- POST /api/chat      챗봇 대화. OpenRouter 가 만드는 답을 받는 대로 SSE 로 흘려보낸다.
- GET  /docs          API 문서(Scalar). 내용은 api_docs.py 의 OpenAPI 문서(GET /openapi.json)다.

CSV 세 개(MBTI 설명, MBTI별 강아지, DBTI 유형)는 서버가 시작할 때 한 번 읽는다.
챗봇에는 시스템 프롬프트로 통째로 넣고, 화면에는 강아지 카드와 검사 결과용으로 넘긴다.
시스템 프롬프트에는 캐시 표시를 붙여, 5분 안에 오는 다음 요청은 그 부분을 캐시에서 읽게 한다.
"""
import csv
import json
import logging
import os
import re
import threading
import time
from collections import deque
from pathlib import Path
from urllib.parse import quote

import requests
from flask import Flask, Response, jsonify, render_template, request

import api_docs

BASE_DIR = Path(__file__).resolve().parent

# 챗봇 설정. 다른 홈서버 챗봇(학과 사이트, easyGym)과 같은 환경 변수 이름을 쓴다.
OPENROUTER_API_URL = os.environ.get("OPENROUTER_API_URL") or "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL = os.environ.get("OPENROUTER_MODEL") or "anthropic/claude-haiku-5.5"
# 추론 강도. 비워 두면 보내지 않는다.
OPENROUTER_REASONING_EFFORT = os.environ.get("OPENROUTER_REASONING_EFFORT", "low")
# 먼저 보낼 처리 업체(OpenRouter provider). 같은 모델을 여러 업체가 처리하고 캐시는 업체마다 따로라서,
# 한 업체로 모아야 다음 요청이 캐시를 쓴다. 쉼표로 여러 곳을 적고, 비우면 보내지 않는다.
# 적은 업체가 실패하면 OpenRouter 가 다른 업체로 넘긴다.
OPENROUTER_PROVIDER_ORDER = [
    name.strip() for name in os.environ.get("OPENROUTER_PROVIDER_ORDER", "anthropic").split(",") if name.strip()
]

MAX_MESSAGES = 12           # 한 번에 보내는 최근 대화 수
MAX_USER_CHARS = 500        # 사용자 메시지 한 개의 최대 길이(화면 입력 칸과 같다)
MAX_ASSISTANT_CHARS = 3000  # 이전 답 한 개를 다시 보낼 때의 최대 길이
MAX_OUTPUT_TOKENS = 1500

# 공개 데모라 키 사용량을 묶어 둔다. 프로세스 메모리에서 세므로 gunicorn 워커는 1개로 둔다(Dockerfile).
IP_LIMIT, IP_WINDOW = 20, 10 * 60      # 한 주소에서 10분에 20번
ALL_LIMIT, ALL_WINDOW = 300, 60 * 60   # 모두 합쳐 한 시간에 300번

ERROR_TEXT = "지금은 답을 만들 수 없어요. 잠시 후 다시 시도해 주세요."

app = Flask(__name__)
app.logger.setLevel(logging.INFO)  # 챗봇 사용량(캐시 읽기·쓰기 포함)을 요청마다 한 줄씩 남긴다


# ---------- 데이터 ----------

def read_csv(relative_path, key):
    with open(BASE_DIR / relative_path, encoding="utf-8-sig", newline="") as f:
        return {row[key].strip(): row for row in csv.DictReader(f)}


def split_lines(text):
    return [line.strip() for line in text.splitlines() if line.strip()]


def dbti_traits(description):
    """'1. ...\n2. ...' 형태의 특징 설명을 항목 목록으로 바꾼다(한 줄에 '...,5. ...'처럼 붙은 것도 나눈다)."""
    parts = re.split(r"(?:^|[\s,])\d+\.\s*", description.strip())
    return [part.strip() for part in parts if part.strip()]


MBTI_TYPES = read_csv("static/mbti/csv/mbti_types.csv", "MBTI")
DOG_MATCH = read_csv("static/mbti/csv/dog_match.csv", "MBTI")
DBTI_TYPES = read_csv("static/dbti/csv/dbti_types.csv", "DBTI")


def dog_card(mbti):
    """dog_match.csv 한 줄을 화면 카드에 쓰는 모양으로 바꾼다. Dog 칸은 '별명, 견종' 형태다."""
    row = DOG_MATCH[mbti]
    nickname, _, breed = row["Dog"].rpartition(", ")
    breed = breed.strip()
    return {
        "mbti": mbti,
        "mbtiName": MBTI_TYPES[mbti]["Type Name"] if mbti in MBTI_TYPES else "",
        "breed": breed,
        "nickname": nickname.strip(),
        "traits": split_lines(row["Personality"]),
        "image": row["Img URL"].strip(),
        "link": "https://namu.wiki/w/" + quote(breed),
    }


def page_data():
    """화면에 넘기는 자료. 강아지 카드와 DBTI 검사 결과 창에 쓴다."""
    return {
        "dogs": {mbti: dog_card(mbti) for mbti in DOG_MATCH},
        "dbti": {
            code: {
                "name": row["Type Name"].strip(),
                "traits": dbti_traits(row["Description"]),
                "solution": row["Solution"].strip(),
            }
            for code, row in DBTI_TYPES.items()
        },
    }


def build_system_prompt():
    """chatbot/system-prompt.txt 의 안내 뒤에 CSV 세 개의 내용을 붙인다.

    사진·링크 주소는 넣지 않는다. 사진은 화면이 dog_match.csv 에서 직접 꺼내 카드로 보여 준다.
    """
    guide = (BASE_DIR / "chatbot" / "system-prompt.txt").read_text(encoding="utf-8").strip()
    out = [guide, "", "## 자료 1. MBTI 유형 설명 (mbti_types.csv)"]
    for code, row in MBTI_TYPES.items():
        out.append(f"- {code} {row['Type Name'].strip()}: {row['Description'].strip()}")
    out += ["", "## 자료 2. MBTI별 어울리는 강아지 (dog_match.csv)"]
    for code in DOG_MATCH:
        card = dog_card(code)
        out.append(f"- {code} → {card['breed']} (별명: {card['nickname']}) / 성격: {' / '.join(card['traits'])}")
    out += ["", "## 자료 3. 반려견 성향 유형 DBTI 16가지 (dbti_types.csv)"]
    for code, row in DBTI_TYPES.items():
        out.append(f"- {code} {row['Type Name'].strip()}")
        out.append(f"  특징: {' / '.join(dbti_traits(row['Description']))}")
        out.append(f"  양육 방법: {row['Solution'].strip()}")
    return "\n".join(out)


PAGE_DATA = page_data()
SYSTEM_PROMPT = build_system_prompt()


# ---------- 사용량 제한 ----------

_rate_lock = threading.Lock()
_hits = {}  # 이름 -> 최근 요청 시각(deque)


def _recent(key, window, now):
    q = _hits.setdefault(key, deque())
    while q and q[0] <= now - window:
        q.popleft()
    return q


def take_chat_quota(ip, now=None):
    """요청 한 번을 쓸 수 있으면 세고 True, 한도를 넘었으면 False."""
    now = time.monotonic() if now is None else now
    with _rate_lock:
        per_ip = _recent("ip:" + ip, IP_WINDOW, now)
        total = _recent("all", ALL_WINDOW, now)
        if len(per_ip) >= IP_LIMIT or len(total) >= ALL_LIMIT:
            return False
        per_ip.append(now)
        total.append(now)
        if len(_hits) > 10_000:  # 오래된 주소 기록을 정리한다
            for key in [k for k, q in _hits.items() if k != "all" and (not q or q[-1] <= now - IP_WINDOW)]:
                del _hits[key]
        return True


def client_ip():
    # 앱은 127.0.0.1 에만 열려 있고 Cloudflare Tunnel 을 거쳐서만 들어오므로 이 헤더를 믿는다.
    return request.headers.get("CF-Connecting-IP") or request.remote_addr or "?"


# ---------- 화면 ----------

@app.route("/")
def home():
    response = app.make_response(render_template("index.html", page_data=PAGE_DATA))
    # 화면에 CSV 자료와 스크립트가 들어 있으므로, 배포하면 바로 새 화면이 보이게 브라우저가 매번 확인하게 한다.
    response.headers["Cache-Control"] = "no-cache"
    return response


# ---------- API 문서 ----------

@app.get("/openapi.json")
def openapi_document():
    return jsonify(api_docs.OPENAPI)


@app.get("/docs")
def docs():
    response = app.make_response(api_docs.scalar_html("DBTI API 문서", "/openapi.json"))
    response.headers["Cache-Control"] = "no-cache"
    return response


# ---------- 챗봇 ----------

def clean_messages(raw):
    """화면이 보낸 대화를 검사해 OpenRouter 에 보낼 모양으로 만든다. 받을 수 없으면 (None, 이유)."""
    if not isinstance(raw, list) or not raw:
        return None, "대화 내용이 없어요."
    out = []
    for item in raw[-MAX_MESSAGES:]:
        if not isinstance(item, dict):
            return None, "대화 형식이 올바르지 않아요."
        role, content = item.get("role"), item.get("content")
        if role not in ("user", "assistant") or not isinstance(content, str):
            return None, "대화 형식이 올바르지 않아요."
        content = content.strip()
        if not content:
            continue
        if role == "user" and len(content) > MAX_USER_CHARS:
            return None, f"메시지는 {MAX_USER_CHARS}자까지 보낼 수 있어요."
        content = content[:MAX_ASSISTANT_CHARS]
        if out and out[-1]["role"] == role:  # 같은 쪽이 연달아 말했으면 합친다
            out[-1]["content"] += "\n\n" + content
        else:
            out.append({"role": role, "content": content})
    while out and out[0]["role"] != "user":  # 대화는 사용자 말로 시작해야 한다
        out.pop(0)
    if not out or out[-1]["role"] != "user":
        return None, "마지막 메시지가 없어요."
    return out, None


def system_message():
    """시스템 프롬프트에 캐시 표시를 붙인다.

    시스템 프롬프트는 모든 대화에서 같으므로, 5분 안에 오는 다음 요청은 이 부분을 캐시에서 읽는다
    (입력 가격의 1/10). 처음 한 번은 캐시에 쓰는 값(1.25배)을 낸다.
    """
    return {
        "role": "system",
        "content": [{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
    }


def log_usage(usage, served_by):
    details = usage.get("prompt_tokens_details") or {}
    app.logger.info(
        "챗봇 사용량: 처리 %s, 입력 %s토큰(캐시 읽기 %s, 캐시 쓰기 %s), 출력 %s토큰, 비용 $%s",
        served_by or "?",
        usage.get("prompt_tokens"),
        details.get("cached_tokens", 0),
        details.get("cache_write_tokens", 0),
        usage.get("completion_tokens"),
        usage.get("cost"),
    )


def sse(event):
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def relay(upstream):
    """OpenRouter 의 SSE 에서 답 글자만 꺼내 화면으로 보낸다. [DONE] 을 받지 못하고 끝나면 오류로 알린다.

    마지막 조각에 실려 오는 사용량(캐시 포함)과 처리 업체는 기록으로 남긴다.
    """
    completed = False
    usage, served_by = None, None
    try:
        for line in upstream.iter_lines():
            if not line or line.startswith(b":"):  # 빈 줄, 연결 유지용 주석(": OPENROUTER PROCESSING")
                continue
            if not line.startswith(b"data:"):
                continue
            data = line[5:].strip()
            if data == b"[DONE]":
                completed = True
                break
            chunk = json.loads(data)
            if chunk.get("error"):
                app.logger.error("OpenRouter 스트림 오류: %s", str(chunk["error"])[:300])
                yield sse({"type": "error", "message": ERROR_TEXT})
                return
            served_by = chunk.get("provider") or served_by
            if isinstance(chunk.get("usage"), dict):
                usage = chunk["usage"]
            for choice in chunk.get("choices") or []:
                text = (choice.get("delta") or {}).get("content")
                if text:
                    yield sse({"type": "text", "text": text})
        if usage:
            log_usage(usage, served_by)
        if completed:
            yield sse({"type": "done"})
        else:
            app.logger.error("OpenRouter 스트림이 [DONE] 없이 끝났습니다.")
            yield sse({"type": "error", "message": ERROR_TEXT})
    except (requests.RequestException, ValueError) as e:
        app.logger.error("OpenRouter 스트림을 읽다 실패: %s", e)
        yield sse({"type": "error", "message": ERROR_TEXT})
    finally:
        upstream.close()


@app.post("/api/chat")
def chat():
    body = request.get_json(silent=True)
    messages, problem = clean_messages(body.get("messages") if isinstance(body, dict) else None)
    if problem:
        return jsonify(error=problem), 400

    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        app.logger.error("OPENROUTER_API_KEY 가 없어 챗봇 답을 만들 수 없습니다.")
        return jsonify(error="챗봇이 아직 준비되지 않았어요."), 503

    if not take_chat_quota(client_ip()):
        return jsonify(error="질문이 많아 잠시 쉬어 가요. 몇 분 뒤에 다시 물어봐 주세요."), 429

    payload = {
        "model": OPENROUTER_MODEL,
        "messages": [system_message()] + messages,
        "stream": True,
        "max_tokens": MAX_OUTPUT_TOKENS,
    }
    if OPENROUTER_REASONING_EFFORT:
        payload["reasoning"] = {"effort": OPENROUTER_REASONING_EFFORT}
    if OPENROUTER_PROVIDER_ORDER:
        payload["provider"] = {"order": OPENROUTER_PROVIDER_ORDER}

    try:
        upstream = requests.post(
            OPENROUTER_API_URL,
            json=payload,
            headers={"Authorization": f"Bearer {api_key}"},
            stream=True,
            timeout=(10, 120),
        )
    except requests.RequestException as e:
        app.logger.error("OpenRouter 에 연결하지 못했습니다: %s", e)
        return jsonify(error=ERROR_TEXT), 502
    if upstream.status_code != 200:
        app.logger.error("OpenRouter 오류 %s: %s", upstream.status_code, upstream.text[:300])
        upstream.close()
        return jsonify(error=ERROR_TEXT), 502

    return Response(
        relay(upstream),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
