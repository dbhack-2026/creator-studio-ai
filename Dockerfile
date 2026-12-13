FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg espeak-ng fonts-dejavu-core libsndfile1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt requirements-kokoro.txt ./
ARG ENABLE_KOKORO=0
RUN if [ "$ENABLE_KOKORO" = 1 ]; then pip install --no-cache-dir -r requirements-kokoro.txt; else pip install --no-cache-dir -r requirements.txt; fi
COPY creator_studio creator_studio
COPY examples examples
RUN useradd -m -u 10001 studio && mkdir /app/data /app/cache && chown studio:studio /app/data /app/cache
USER studio
ENV CREATOR_DATA=/app/data
EXPOSE 8000
CMD ["python","-m","uvicorn","creator_studio.cloud:app","--host","0.0.0.0","--port","8000","--workers","1"]
