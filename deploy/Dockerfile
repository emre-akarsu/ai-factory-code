# Not built or run by the factory's tests: no container runtime was available where this was written. Build it and run scripts/test_all.py inside before trusting it.
FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils tesseract-ocr && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 app && mkdir /data && chown app /data
WORKDIR /srv
COPY --chown=app . /srv
USER app
EXPOSE 8300
HEALTHCHECK --interval=30s --timeout=5s CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8300/api/health', timeout=3)"
# --secure-cookies because the proxy in front speaks HTTPS. Email settings come from product.json; SMTP_USER and SMTP_PASSWORD from the environment.
CMD ["python3", "apps/accountant/server.py", "--host", "0.0.0.0", "--port", "8300", "--db", "/data/app.db", "--secure-cookies"]
