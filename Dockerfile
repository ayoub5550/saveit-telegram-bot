FROM python:3.11-slim

WORKDIR /app

RUN pip install --no-cache-dir \
    python-telegram-bot[webhooks]==21.6 \
    aiohttp>=3.9.0 \
    Pillow>=10.0.0

COPY bot.py .

RUN mkdir -p /data

EXPOSE 8080

CMD ["python", "bot.py"]
