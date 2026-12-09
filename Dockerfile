FROM python:3.12-alpine
WORKDIR /app
COPY server.py theme_schema.py ./
COPY static ./static
ENV GARY_SITE_HOST=0.0.0.0 GARY_SITE_PORT=3077 GARY_SITE_DB=/data/beta.db PYTHONUNBUFFERED=1
RUN adduser -D -u 10001 site && mkdir -p /data && chown site /data
USER site
EXPOSE 3077
HEALTHCHECK --interval=30s --timeout=3s CMD wget -qO- http://127.0.0.1:3077/healthz || exit 1
CMD ["python3", "server.py"]
