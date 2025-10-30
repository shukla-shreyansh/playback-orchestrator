FROM python:3.12-slim

# Install Rust toolchain and Python build tools
RUN apt-get update && \
    apt-get install -y build-essential curl && \
    curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y && \
    export PATH="/root/.cargo/bin:$PATH" && \
    echo 'export PATH="/root/.cargo/bin:$PATH"' >> /root/.profile

# Add Rust to PATH globally in container
ENV PATH="/root/.cargo/bin:${PATH}"

# Set work directory
WORKDIR /app

# Copy requirements file
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the application files
COPY . .

# Expose the application port
EXPOSE 8001

# Run the FastAPI app using Uvicorn
CMD ["uvicorn", "mock_video_api:app", "--host", "0.0.0.0", "--port", "8001"]

