# Team Video Studio, packaged for hosting (Render, or any Docker host).
FROM ubuntu:24.04

# ffmpeg renders and voices the videos; fontconfig and the fonts are what the charts and captions are drawn with.
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      python3 python3-venv ffmpeg fontconfig fonts-inter fonts-dejavu-core ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && fc-cache -f

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PATH=/opt/venv/bin:$PATH \
    STUDIO_HOSTED=1 \
    STUDIO_DATA_DIR=/var/data

WORKDIR /app
COPY requirements.txt .
RUN python3 -m venv /opt/venv && pip install -r requirements.txt "gunicorn>=23"
COPY . .

# Videos, the database and settings live here. On Render this is the persistent disk.
RUN mkdir -p /var/data
EXPOSE 10000
CMD ["gunicorn", "-c", "gunicorn.conf.py", "wsgi:app"]
