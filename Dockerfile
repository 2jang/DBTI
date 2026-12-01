# 홈서버용 이미지. Flask 개발 서버(python app.py) 대신 gunicorn 으로 실행한다.
FROM python:3.12-slim

# print 로 찍는 내용이 바로 로그에 나오게 한다.
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# 의존성 먼저 (레이어 캐시 활용).
# gunicorn 은 컨테이너에서만 쓰므로(Windows 에서는 실행되지 않는다) requirements.txt 에 넣지 않고 여기서 설치한다.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt "gunicorn~=27.0"

# app.py 가 CSV 를 상대 경로(static/...)로 읽으므로 실행 위치는 /app 이어야 한다.
COPY . .

# root 가 아닌 계정으로 실행한다. 앱은 파일을 쓰지 않는다.
RUN useradd --system --no-create-home app
USER app

EXPOSE 5000

# workers=1 고정. app.py 가 가장 최근 검사 결과를 프로세스 안의 변수(latest_dbti_result)에
# 두기 때문이다. 워커를 늘리면 /submit_dbti 를 받은 프로세스와 /kakao_api 를 받은 프로세스가
# 달라져 방금 저장한 결과를 찾지 못한다. 동시 요청은 스레드로 처리한다.
# 제어용 소켓(gunicornc)은 쓰지 않으므로 끈다. 켜 두면 홈 폴더가 없어 시작할 때마다 오류가 찍힌다.
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4", \
     "--worker-tmp-dir", "/dev/shm", "--no-control-socket", "--access-logfile", "-", "app:app"]
