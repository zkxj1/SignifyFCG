# Signify FCG Docker Image
# Multi-stage build for optimized production deployment

# Build stage
FROM python:3.11-slim as builder

# Install build dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

# Create virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy requirements and install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Runtime stage
FROM python:3.11-slim

# Install runtime dependencies
RUN apt-get update && apt-get install -y \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
RUN useradd -m -u 1000 fcguser && \
    mkdir -p /home/fcguser/app/logs && \
    chown -R fcguser:fcguser /home/fcguser

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Set working directory
WORKDIR /home/fcguser/app

# Copy application code
COPY --chown=fcguser:fcguser . .

# Create necessary directories
RUN mkdir -p logs config && \
    chown -R fcguser:fcguser .

# Switch to non-root user
USER fcguser

# Environment variables (can be overridden)
ENV PYTHONUNBUFFERED=1
ENV LOG_DIR=/home/fcguser/app/logs
ENV ENVIRONMENT=production

# Health check endpoint
EXPOSE 8080

# Default command (can be overridden)
CMD ["python", "-m", "services.fcg_gemini_service"]