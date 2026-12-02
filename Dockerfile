FROM node:22-bookworm-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim
WORKDIR /app
COPY requirements-app.txt ./
RUN pip install --no-cache-dir -r requirements-app.txt
COPY src/ src/
COPY --from=frontend /app/frontend/dist frontend/dist
RUN useradd --system --no-create-home app
USER app
EXPOSE 8000
CMD ["uvicorn","src.application.api:app","--host","0.0.0.0","--port","8000","--limit-concurrency","40"]
