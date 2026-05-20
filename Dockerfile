FROM python:3.11-slim

# Install ffmpeg for audio conversion
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN pip install --no-cache-dir \
    python-telegram-bot[webhooks]==21.6 \
    aiohttp>=3.9.0 \
    yt-dlp>=2024.0.0

COPY bot.py .
RUN mkdir -p /data /tmp/downloads

EXPOSE 8080
CMD ["python", "bot.py"]
