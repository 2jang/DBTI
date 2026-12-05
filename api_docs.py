"""API 문서. GET /docs 는 Scalar 화면, GET /openapi.json 은 그 화면이 읽는 OpenAPI 문서다.

Flask 는 OpenAPI 문서를 만들어 주지 않으므로 아래 OPENAPI 에 직접 적는다.
app.py 의 라우트나 응답을 바꾸면 여기도 같이 고친다(tests/test_app.py 가 경로 목록을 대조한다).
"""
import html
import json

# Scalar 스크립트는 jsDelivr 에서 버전을 고정해 받고, 무결성 해시(SRI)로 받은 파일이 그 버전 그대로인지 브라우저가 확인한다.
SCALAR_VERSION = "1.87.0"
SCALAR_SCRIPT = f"https://cdn.jsdelivr.net/npm/@scalar/api-reference@{SCALAR_VERSION}/dist/browser/standalone.js"
SCALAR_INTEGRITY = "sha384-+sgZYb2eSTs2GLw3iFI0qYbCoogQntMNTpDj7r+JdL53zyrzVGjlh2zhF9SPmc7M"


def scalar_html(title, openapi_url):
    config = {
        "url": openapi_url,
        "agent": {"disabled": True},  # AI 질문 기능은 문서를 Scalar 서버로 올리므로 끈다
        "telemetry": False,
        "showDeveloperTools": "never",
    }
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
</head>
<body>
<div id="app"></div>
<script src="{SCALAR_SCRIPT}" integrity="{SCALAR_INTEGRITY}" crossorigin="anonymous"></script>
<script>Scalar.createApiReference("#app", {json.dumps(config)});</script>
</body>
</html>
"""


ERROR_SCHEMA = {
    "type": "object",
    "required": ["error"],
    "properties": {"error": {"type": "string", "description": "화면에 그대로 보여 줄 수 있는 안내 문구"}},
}


def _error(description, example):
    return {
        "description": description,
        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}, "example": {"error": example}}},
    }


OPENAPI = {
    "openapi": "3.1.0",
    "info": {
        "title": "DBTI API",
        "version": "2026.12",
        "description": (
            "반려견 성향(DBTI) 검사와 MBTI 강아지 추천 챗봇이 있는 웹 서버입니다.\n\n"
            "- 검사 채점과 결과 창은 브라우저에서 처리하고, 결과는 서버에 저장하지 않습니다.\n"
            "- 챗봇 답은 OpenRouter(Claude Haiku 5.5)가 만들고, 서버가 받는 대로 SSE 로 흘려보냅니다.\n"
            "- 공개 데모라 한 주소에서 10분에 20번, 모두 합쳐 한 시간에 300번까지만 답합니다."
        ),
    },
    "tags": [
        {"name": "화면", "description": "검사와 챗봇이 있는 웹 페이지"},
        {"name": "챗봇", "description": "MBTI 강아지 추천과 검사 결과 질문"},
    ],
    "paths": {
        "/": {
            "get": {
                "tags": ["화면"],
                "summary": "검사·챗봇 화면",
                "description": (
                    "12문항 검사, 결과 창, 챗봇 창이 있는 HTML 페이지입니다. "
                    "강아지 카드와 DBTI 유형 자료(CSV 세 개를 정리한 것)를 "
                    '`<script id="dbti-data" type="application/json">` 안에 함께 넣어 보냅니다.'
                ),
                "operationId": "home",
                "responses": {
                    "200": {"description": "HTML 페이지 (`Cache-Control: no-cache`)", "content": {"text/html": {"schema": {"type": "string"}}}}
                },
            }
        },
        "/api/chat": {
            "post": {
                "tags": ["챗봇"],
                "summary": "챗봇에게 묻기 (SSE)",
                "description": (
                    "최근 대화를 보내면 답을 받는 대로 `text/event-stream` 으로 돌려줍니다.\n\n"
                    "- 최근 12개만 쓰고, 사용자 메시지는 500자까지 받습니다. 대화는 사용자 말로 시작하고 끝나야 합니다.\n"
                    "- 견종을 추천한 답 끝에는 `[[MBTI:ENFP]]` 같은 표시가 붙습니다. 화면은 이 표시를 강아지 사진 카드로 바꿉니다.\n"
                    "- 각 이벤트는 `data: {json}` 한 줄입니다. `text` 가 여러 번 온 뒤 `done` 으로 끝나고, "
                    "답을 만들다 실패하면 `error` 가 옵니다."
                ),
                "operationId": "chat",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {"$ref": "#/components/schemas/ChatRequest"},
                            "example": {"messages": [{"role": "user", "content": "제 MBTI는 ENFP예요"}]},
                        }
                    },
                },
                "responses": {
                    "200": {
                        "description": "답 조각을 받는 대로 보내는 SSE",
                        "content": {
                            "text/event-stream": {
                                "schema": {"$ref": "#/components/schemas/ChatEvent"},
                                "example": (
                                    'data: {"type": "text", "text": "ENFP는 "}\n\n'
                                    'data: {"type": "text", "text": "활동가예요. 퍼그를 추천해요.\\n[[MBTI:ENFP]]"}\n\n'
                                    'data: {"type": "done"}\n\n'
                                ),
                            }
                        },
                    },
                    "400": _error("대화 형식이 잘못됨", "대화 형식이 올바르지 않아요."),
                    "429": _error("사용량 한도를 넘음", "질문이 많아 잠시 쉬어 가요. 몇 분 뒤에 다시 물어봐 주세요."),
                    "502": _error("OpenRouter 연결이나 응답 실패", "지금은 답을 만들 수 없어요. 잠시 후 다시 시도해 주세요."),
                    "503": _error("서버에 OpenRouter 키가 없음", "챗봇이 아직 준비되지 않았어요."),
                },
            }
        },
    },
    "components": {
        "schemas": {
            "ChatMessage": {
                "type": "object",
                "required": ["role", "content"],
                "properties": {
                    "role": {"type": "string", "enum": ["user", "assistant"]},
                    "content": {"type": "string", "description": "사용자 메시지는 500자까지, 이전 답은 앞 3000자만 씁니다."},
                },
            },
            "ChatRequest": {
                "type": "object",
                "required": ["messages"],
                "properties": {
                    "messages": {
                        "type": "array",
                        "minItems": 1,
                        "description": "지금까지의 대화. 마지막 12개만 씁니다.",
                        "items": {"$ref": "#/components/schemas/ChatMessage"},
                    }
                },
            },
            "ChatEvent": {
                "type": "object",
                "required": ["type"],
                "properties": {
                    "type": {"type": "string", "enum": ["text", "done", "error"]},
                    "text": {"type": "string", "description": "`type` 이 `text` 일 때 이어 붙일 답 조각"},
                    "message": {"type": "string", "description": "`type` 이 `error` 일 때 보여 줄 안내 문구"},
                },
            },
            "Error": ERROR_SCHEMA,
        }
    },
}
