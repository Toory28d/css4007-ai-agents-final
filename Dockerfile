FROM python:3.12-slim AS base
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN mkdir -p /state && chown 10001:10001 /state
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).read()"]
EXPOSE 8000
CMD ["uvicorn","app:app","--host","0.0.0.0","--port","8000","--workers","1","--no-access-log"]

FROM base AS saas
COPY requirements-saas.txt .
RUN pip install --no-cache-dir -r requirements-saas.txt
COPY . .
CMD ["uvicorn","saas:app","--host","0.0.0.0","--port","8000","--workers","1","--no-access-log"]

FROM base AS pilot
COPY . .
