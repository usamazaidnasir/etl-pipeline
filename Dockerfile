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

# Install Python dependencies first (layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy project source
COPY . .

# Create logs directory
RUN mkdir -p logs

# Default command: run full pipeline (both scenarios)
CMD ["python", "main.py"]
