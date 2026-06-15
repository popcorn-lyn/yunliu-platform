FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN groupadd --system zhifutong \
    && useradd --system --gid zhifutong --home-dir /app --shell /usr/sbin/nologin zhifutong

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY . /app
RUN mkdir -p /app/outputs /app/logs \
    && chown -R zhifutong:zhifutong /app

USER zhifutong

EXPOSE 8010

ENV ZHIFUTONG_ALLOWED_ORIGINS=http://127.0.0.1:8010,http://localhost:8010
ENV ZHIFUTONG_AUDIT_LOG_PATH=logs/audit.log

CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8010"]
