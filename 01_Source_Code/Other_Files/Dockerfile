# Nivaran web app. Build from the repository root: docker build -f 01_Source_Code/Other_Files/Dockerfile -t nivaran .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY 06_Setup_Instructions/Requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt

COPY . .
WORKDIR /app/01_Source_Code/Backend
# Static files are collected at build time; WhiteNoise serves them.
RUN DJANGO_SECRET_KEY=build-only-not-used python manage.py collectstatic --noinput \
    && useradd --create-home --uid 10001 nivaran && chown -R nivaran /app
USER nivaran

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health/', timeout=4).status == 200 else 1)"
ENTRYPOINT ["scripts/docker-entrypoint.sh"]
CMD ["gunicorn", "config.wsgi", "--bind", "0.0.0.0:8000", "--workers", "3", "--threads", "2", "--access-logfile", "-"]
