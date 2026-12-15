FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    RADAR_HOST=0.0.0.0 \
    RADAR_PORT=8765 \
    RADAR_DATA_DIR=/data

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY app.py /app/app.py
COPY core/ /app/core/
COPY scraper/ /app/scraper/
COPY static/ /app/static/
COPY tools/ /app/tools/
COPY data/incoming_prices/README_IMPORT.txt /app/data/incoming_prices/README_IMPORT.txt

RUN useradd --create-home --shell /usr/sbin/nologin radar \
    && mkdir -p /data/incoming_prices \
    && chown -R radar:radar /app /data

USER radar
VOLUME ["/data"]
EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os,urllib.request; p=os.environ.get('PORT') or os.environ.get('RADAR_PORT','8765'); urllib.request.urlopen(f'http://127.0.0.1:{p}/api/health', timeout=4)"

CMD ["python", "app.py"]
