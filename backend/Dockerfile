FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MEM0_DATA_DIR=/app/data/mem0

WORKDIR /app

# Install curl (healthcheck), libatomic1 (required by Playwright's bundled Node driver on slim),
# ca-certificates, and CJK fonts so Chinese/Japanese webpage screenshots render cleanly.
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    libatomic1 \
    fonts-wqy-zenhei \
    && rm -rf /var/lib/apt/lists/*

# Install python dependencies with pip cache mount for fast rebuilds
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --upgrade pip && \
    pip install -r requirements.txt

# Install Chromium and its OS runtime dependencies for the built-in browser agent
RUN python -m playwright install --with-deps chromium && \
    rm -rf /var/lib/apt/lists/*

# Create directory for Mem0 history persistence
RUN mkdir -p /app/data/mem0

# Copy application source code
COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
