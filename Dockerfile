FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

EXPOSE 8000

# Prepara la base (esquema y datos de demostración si SEED_DEMO=1) y arranca el servidor.
CMD ["sh", "-c", "python render_init.py && gunicorn run:app --bind 0.0.0.0:${PORT:-8000}"]
