# Site React + API FastAPI dans un seul conteneur (port 7860, convention Hugging Face Spaces).
#   docker build -t aeronav . && docker run -p 7860:7860 --env-file .env aeronav
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
RUN useradd -m -u 1000 user
WORKDIR /app
COPY requirements-docker.txt .
RUN pip install --no-cache-dir -r requirements-docker.txt
COPY src/ src/
COPY backend/ backend/
COPY data/inputs/ data/inputs/
COPY data/processed/ data/processed/
COPY --chown=user data/local/ data/local/
COPY results/*.csv results/
COPY --from=web /web/dist frontend/dist
USER user
ENV PYTHONUNBUFFERED=1 PYTHONUTF8=1 HOME=/home/user
# Réglages pour un hébergement à 512 Mo de mémoire
ENV AERONAV_CTX_CACHE=1 MALLOC_ARENA_MAX=2 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
EXPOSE 7860
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "7860"]
