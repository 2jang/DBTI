# 홈서버용 이미지. Flask 개발 서버(python app.py) 대신 gunicorn 으로 실행한다.
FROM python:3.12-slim

# print 로 찍는 내용이 바로 로그에 나오게 한다.
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# 의존성 먼저 (레이어 캐시 활용).
# gunicorn 은 컨테이너에서만 쓰므로(Windows 에서는 실행되지 않는다) requirements.txt 에 넣지 않고 여기서 설치한다.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt "gunicorn~=27.0"

COPY . .

# root 가 아닌 계정으로 실행한다. 앱은 파일을 쓰지 않는다.
RUN useradd --system --no-create-home app
USER app

EXPOSE 5000

# 워커 1개, 스레드 16개.
# - 워커를 1개로 두는 이유: 챗봇 사용량 제한(app.py 의 take_chat_quota)을 프로세스 메모리에서 세기 때문이다.
#   워커를 늘리면 한도도 워커 수만큼 늘어난다.
# - 챗봇 답을 흘려보내는 동안 요청 하나가 스레드 하나를 잡고 있으므로 스레드를 넉넉히 둔다.
# 제어용 소켓(gunicornc)은 쓰지 않으므로 끈다. 켜 두면 홈 폴더가 없어 시작할 때마다 오류가 찍힌다.
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "16", \
     "--worker-tmp-dir", "/dev/shm", "--no-control-socket", "--access-logfile", "-", "app:app"]
