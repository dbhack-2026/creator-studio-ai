FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg espeak-ng fonts-dejavu-core libsndfile1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY creator_studio creator_studio
COPY examples examples
RUN useradd -m studio && mkdir /app/data && chown studio:studio /app/data
USER studio
ENV CREATOR_DATA=/app/data
EXPOSE 8000
CMD ["python","-m","uvicorn","creator_studio.api:app","--host","0.0.0.0","--port","8000"]
