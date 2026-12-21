# Build context is the repository root. The Phase 2 scout reads shared PNGs.
FROM python:3.12-slim
WORKDIR /srv/backend
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 SQLITE_PATH=/tmp/exohabitat.db
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY backend/evals/latest_report.json ./evals/latest_report.json
COPY frontend/public/heightmaps /srv/frontend/public/heightmaps
USER 1000:1000
EXPOSE 7860
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860"]
