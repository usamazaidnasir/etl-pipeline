# Production Dockerfile for ETL Pipeline
# Python 3.11 slim for minimal image size
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies for psycopg2
RUN apt-get update && apt-get install -y \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements file first (better Docker caching)
COPY requirements.txt .

# Upgrade pip and install dependencies
RUN pip install --upgrade pip \
    && pip install --no-cache-dir --default-timeout=1000 --retries=5 -r requirements.txt

# Copy project source
COPY . .

# Create logs directory
RUN mkdir -p logs

# Default command: run full pipeline
CMD ["python", "main.py"]