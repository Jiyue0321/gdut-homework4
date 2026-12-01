# Vue 前端 + FastAPI 的一体化镜像。
# 构建：docker build -t mockstar .
# 运行：docker run --rm -p 8000:8000 --env-file .env mockstar

FROM node:24-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install -r requirements.txt
COPY . .
COPY --from=web /web/dist ./frontend/dist
EXPOSE 8000
CMD ["uvicorn", "interview_api:app", "--host", "0.0.0.0", "--port", "8000"]
