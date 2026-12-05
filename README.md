# DBTI 🐾 MBTI와 맞는 강아지 찾기 & 반려견 성향 분석 서비스
[![status](https://img.shields.io/endpoint?url=https%3A%2F%2Fstatus.2jang.dev%2Fapi%2Fbadges%3Fid%3Ddbti%26label%3Dstatus%26up%3DOnline%26down%3DOffline%26colorUp%3D10b981%26colorDown%3Ddf484a&style=for-the-badge&logo=cloudflare&logoColor=white&labelColor=065f46)](https://status.2jang.dev)
[![Python](https://img.shields.io/badge/Python-3.9%2B-blue?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.1.1-black?style=for-the-badge&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)

DBTI 프로젝트는 사용자의 MBTI 성향에 맞는 반려견을 추천하고, 성격검사를 통해 반려견의 성격 유형(DBTI)을 분석하여  
반려자에게 양육에 대한 이해를 돕고 맞춤형 정보를 제공하는 서비스입니다.  
처음에는 카카오톡 챗봇(카카오 i 오픈빌더 스킬 서버)으로 만들었고, 지금은 웹페이지 안의 챗봇으로 바꿨습니다.

데모: https://dbti.2jang.dev

## ✨ 주요 기능

- 💬 **MBTI 강아지 추천 챗봇**:
    - 웹페이지 오른쪽 아래 챗봇에 MBTI를 보내면, 성향에 맞는 견종과 그 견종의 특징을 사진 카드와 함께 알려 줍니다.
    - "enfp", "엔프피"처럼 써도 알아듣고, 반려견 성향 검사 결과나 반려 생활에 관한 질문에도 답합니다.
    - 답은 OpenRouter를 거쳐 Claude Haiku 5.5가 만들고, 화면에 받는 대로 이어서 나옵니다.

- 🐕 **DBTI 반려견 성향 검사**:
    - 웹페이지에서 12가지 설문을 통해 반려견의 DBTI 유형을 분석합니다.
    - 결과 창에 유형의 특징과 양육 방법이 나오고, 버튼을 누르면 챗봇에게 이어서 물어볼 수 있습니다.

## 💬 챗봇 구성

- CSV 세 개(`mbti_types.csv`, `dog_match.csv`, `dbti_types.csv`)를 서버가 시작할 때 읽어, 챗봇 안내문(`chatbot/system-prompt.txt`) 뒤에 붙여 시스템 프롬프트로 넣습니다. 자료가 각각 16줄이라 따로 검색(RAG)하지 않습니다.
- 챗봇이 강아지를 추천하면 답 끝에 `[[MBTI:ENFP]]` 같은 표시를 붙이고, 화면이 그 표시를 `dog_match.csv`의 사진·특징 카드로 바꿉니다. 사진 주소는 모델이 아니라 CSV에서 가져옵니다.
- 서버(`POST /api/chat`)는 OpenRouter의 스트리밍 응답에서 답 글자만 꺼내 SSE로 화면에 보냅니다.
- **프롬프트 캐싱**: 시스템 프롬프트(약 8,600토큰)에 캐시 표시(`cache_control`)를 붙입니다. 5분 안에 오는 다음 질문은 이 부분을 캐시에서 읽어, 질문 한 번의 비용이 약 $0.0012에서 $0.0002로 줄어듭니다. 같은 모델을 여러 업체가 처리하고 캐시는 업체마다 따로라서, 요청을 Anthropic으로 먼저 보냅니다(`OPENROUTER_PROVIDER_ORDER`).
- 요청마다 입력·출력 토큰, 캐시 읽기·쓰기 토큰, 비용을 서버 기록에 한 줄씩 남깁니다.
- 공개 데모라 한 주소에서 10분에 20번, 모두 합쳐 한 시간에 300번까지만 답합니다.

## 🏗️ 프로젝트 구조

```text
DBTI/
│
├── app.py                      # Flask 서버 (화면, 챗봇 API)
├── chatbot/
│   └── system-prompt.txt       # 챗봇 안내문 (CSV 내용은 서버가 뒤에 붙인다)
├── tests/
│   └── test_app.py             # 테스트 코드
│
├── static/
│   ├── dbti/
│   │   └── csv/dbti_types.csv  # DBTI 설명
│   │
│   └── mbti/
│       ├── csv/
│       │   ├── dog_match.csv   # 추천 견종 정보
│       │   └── mbti_types.csv  # MBTI 설명
│       │
│       └── mbti_crawling.py    # 크롤링 스크립트
│
└── templates/
    └── index.html              # DBTI 검사와 챗봇 웹 페이지
```

## 🚀 설치 및 실행 방법

- Python 3.9 이상

### pip 패키지

프로젝트 실행에 필요한 패키지는 `requirements.txt` 파일에 있습니다. 서버는 Flask와 requests만 쓰고, BeautifulSoup4는 크롤링 스크립트용입니다.

### 서버 실행

1.  **저장소 클론 또는 다운로드**:
    ```bash
    git clone https://github.com/2jang/DBTI.git
    cd DBTI
    ```

2.  **필요한 패키지 설치**:
    ```bash
    pip install -r requirements.txt
    ```

3.  **OpenRouter 키 설정**: 챗봇이 쓰는 키를 환경 변수로 넣습니다. 키가 없어도 화면과 검사는 되고, 챗봇만 답하지 못합니다.
    ```bash
    export OPENROUTER_API_KEY=발급받은_키
    # Windows PowerShell: $env:OPENROUTER_API_KEY="발급받은_키"
    ```

4.  **Flask 애플리케이션 실행**:
    ```bash
    python app.py
    ```
    `http://localhost:5000`에서 실행됩니다.

### 환경 변수

| 이름 | 기본값 | 설명 |
|---|---|---|
| `OPENROUTER_API_KEY` | 없음 | OpenRouter API 키 |
| `OPENROUTER_MODEL` | `anthropic/claude-haiku-5.5` | 챗봇 모델 |
| `OPENROUTER_REASONING_EFFORT` | `low` | 추론 강도. 비우면 보내지 않습니다. |
| `OPENROUTER_PROVIDER_ORDER` | `anthropic` | 먼저 보낼 처리 업체(쉼표로 여러 곳). 캐시가 맞도록 한 업체로 모읍니다. 비우면 보내지 않습니다. |
| `OPENROUTER_API_URL` | `https://openrouter.ai/api/v1/chat/completions` | 시험할 때 가짜 서버로 바꿀 수 있습니다. |

### 테스트

```bash
python -m pytest
```

OpenRouter를 부르지 않고 가짜 응답으로 시험합니다.

## 🔄 API 엔드포인트

-   **`GET /`**:
    -   DBTI 검사와 챗봇이 있는 메인 웹페이지 (`index.html`)를 제공합니다.

-   **`POST /api/chat`**:
    -   설명: 챗봇 대화. 최근 대화(최대 12개)를 받아 OpenRouter에 보내고, 답을 받는 대로 SSE(`text/event-stream`)로 돌려줍니다.
    -   요청 (JSON):
        ```json
        {"messages": [{"role": "user", "content": "제 MBTI는 ENFP예요"}]}
        ```
    -   응답 (SSE):
        ```text
        data: {"type": "text", "text": "ENFP는 "}

        data: {"type": "text", "text": "활동가예요. ..."}

        data: {"type": "done"}
        ```
    -   답을 만들다 실패하면 `{"type": "error", "message": "..."}`를 보냅니다. 요청이 잘못되면 400, 키가 없으면 503, 사용량을 넘으면 429를 `{"error": "..."}` 형태로 돌려줍니다.

-   **`GET /docs`**:
    -   API 문서 화면(Scalar). 위 두 엔드포인트를 설명한 OpenAPI 문서(`GET /openapi.json`, `api_docs.py`)를 보여 줍니다.

## 🧩 사용된 기술

-   **언어**: Python, JavaScript
-   **웹 프레임워크**: Flask
-   **챗봇**: OpenRouter (Claude Haiku 5.5), SSE 스트리밍
-   **웹 크롤링**: `BeautifulSoup4`
-   **테스팅**: `pytest`

## 🌟 특징

-   **CSV를 그대로 쓰는 챗봇**: 자료를 시스템 프롬프트에 모두 넣어, CSV를 고치면 서버를 다시 켤 때 챗봇 답에도 반영됩니다.
-   **스트리밍 응답**: 답을 다 만들 때까지 기다리지 않고, 받는 대로 화면에 이어 씁니다.
-   **웹 크롤링을 통한 데이터 구축**: 크롤링 스크립트로 외부 웹사이트에서 MBTI 관련 데이터를 수집하고 CSV 파일로 저장

## 🤝 기여하기

버그 리포트, 기능 제안, 코드 개선 등 모든 종류의 기여를 환영합니다!
1.  이 저장소를 Fork합니다.
2.  새로운 기능 브랜치를 생성합니다. (`git checkout -b feature/AmazingFeature`)
3.  변경 사항을 커밋합니다. (`git commit -m 'Add some AmazingFeature'`)
4.  브랜치에 푸시합니다. (`git push origin feature/AmazingFeature`)
5.  Pull Request를 생성합니다.

## 📝 라이센스

이 프로젝트는 [MIT 라이센스](LICENSE) 하에 배포됩니다.

## 🙏 감사의 말

-   MBTI 성격 유형 정보 제공: [16Personalities](https://www.16personalities.com)
-   DBTI 관련 아이디어 및 데이터 참고: 포동(fordong.co.kr, 지금은 접속되지 않습니다)

⭐ 이 프로젝트가 마음에 드셨다면 Star를 눌러주세요! ⭐
