### ---------------------------------------------------------------------------
### Frontend: build the static single page app
### W14.22: base images pinned by digest (update: docker pull, read the new digest, rebuild, run the CI)
FROM --platform=$BUILDPLATFORM node:22-alpine@sha256:12f54cafa58d0e96554ae05871e29663ff7241836377dc9a7916449b8adb062c AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

### ---------------------------------------------------------------------------
### Runtime: one Python process serves the API, the frontend and the scheduler
FROM python:3.13-slim@sha256:e123d49d13f666b842ae2b925bf30703910481c67c89edc0a6b42e09d2b2168d

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TZ=Europe/Berlin \
    KBI_DATA_DIR=/data \
    KBI_FRONTEND_DIR=/app/static

### tzdata for local timestamps in the logs, the scheduler ships its own zone data
RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
### The dependencies first, they change far less often than the code
COPY backend/pyproject.toml backend/constraints.txt ./
### W14.22: the tested versions; every installed version recorded in the image
RUN pip install -c constraints.txt . && rm -rf build *.egg-info && pip freeze > /app/requirements.lock
COPY backend/ ./

COPY --from=frontend /frontend/dist ./static

### Set with: docker build . -t ghcr.io/casudo/kickbase-insights:<version> --build-arg VERSION=<version>
ARG VERSION
ARG REVISION
ENV KBI_VERSION=$VERSION \
    KBI_REVISION=$REVISION
### W14.22: the commit the image was built from
LABEL org.opencontainers.image.revision=$REVISION

RUN useradd --create-home --uid 1000 kbi && mkdir -p /data && chown kbi:kbi /data
USER kbi
VOLUME /data
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 CMD ["python", "main.py", "healthcheck"]

### Set entrypoint
CMD ["python", "main.py", "start"]
