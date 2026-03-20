FROM python:3.13-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    openssh-client \
    && rm -rf /var/lib/apt/lists/*

# Copy dependency wheels first (cache layer)
COPY dependencies/ dependencies/
RUN pip install --no-cache-dir \
    dependencies/mcp_server-1.0.0-py3-none-any.whl \
    dependencies/logger_pkg-0.1.0-py3-none-any.whl \
    dependencies/cache_manager-0.1.0-py3-none-any.whl \
    dependencies/error_exception_handler-0.1.0-py3-none-any.whl \
    dependencies/db_accessor-0.1.0-py3-none-any.whl

# Install remaining Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create runtime directories
RUN mkdir -p logs data

# Expose ports: API (8100), Dashboard (8501)
EXPOSE 8100 8501

# Default: run the HTTP API
CMD ["python", "-m", "uvicorn", "api.server:app", "--host", "0.0.0.0", "--port", "8100"]
