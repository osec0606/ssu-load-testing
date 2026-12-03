FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN useradd --create-home appuser && mkdir -p instance && chown appuser instance
USER appuser

EXPOSE 5000

# The demo health-check endpoints, as the app sees itself inside the container
# (the host's port mapping is invisible from in here). Override for real servers.
ENV HEALTH_CHECK_URLS=http://127.0.0.1:5000/backend1/health,http://127.0.0.1:5000/backend2/health

# Threads, not just workers: a load test holds its request open while it runs.
# --preload builds the app (and its tables) once, before the workers fork,
# so two workers never race to create the SQLite tables.
CMD ["gunicorn", "--preload", "--bind", "0.0.0.0:5000", "--workers", "2", "--threads", "8", \
     "--timeout", "300", "app:create_app()"]
