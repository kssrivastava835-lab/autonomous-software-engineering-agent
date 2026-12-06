
# sandbox/Dockerfile

# Lightweight Python 3.11 base image
FROM python:3.11-slim

# Prevent unnecessary Python cache files
ENV PYTHONDONTWRITEBYTECODE=1

# Display Python logs immediately
ENV PYTHONUNBUFFERED=1

# Container working directory
WORKDIR /workspace

# Install pytest
RUN pip install --no-cache-dir "pytest>=8,<10"

# Create non-root user
RUN useradd --create-home --uid 10001 sandboxuser

# Set workspace ownership
RUN chown sandboxuser:sandboxuser /workspace

# Run without root privileges
USER sandboxuser

# Default test command
CMD ["python", "-m", "pytest", "-q"]
