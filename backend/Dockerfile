FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /srv/cloudsentinel
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --timeout 120 --retries 10 -r requirements.txt && python -m pip check
COPY dashboard-requirements.txt .
RUN python -m pip install --no-cache-dir --timeout 120 --retries 10 -r dashboard-requirements.txt && python -m pip check
RUN groupadd --gid 10001 app && useradd --uid 10001 --gid app --no-create-home app \
    && mkdir -p /srv/cloudsentinel/dashboard/static /srv/cloudsentinel/dashboard/templates
COPY app/ app/
COPY alembic.ini .
COPY migrations/ migrations/
USER 10001:10001
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
