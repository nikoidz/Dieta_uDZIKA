FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend
COPY backend/requirements-runtime.lock ./
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements-runtime.lock && python -m pip check

COPY backend/*.py backend/alembic.ini ./
COPY backend/migrations ./migrations
COPY backend/data ./data
COPY backend/web ./web
COPY docs/api/openapi.json /app/docs/api/openapi.json
COPY mobile/app/src/main/res/drawable-nodpi/food_*.webp /app/mobile/app/src/main/res/drawable-nodpi/

USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
