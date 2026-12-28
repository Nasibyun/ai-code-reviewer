FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY package*.json tsconfig.json ./
RUN npm ci
COPY frontend ./frontend
RUN npm run check && npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --uid 10001 reviewer
COPY src ./src
COPY app.py .
COPY --from=ui /ui/dist ./dist
USER reviewer
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.getenv('PORT','8000')+'/health',timeout=3)"
CMD ["sh","-c","exec uvicorn app:app --host 0.0.0.0 --port \"$PORT\""]
