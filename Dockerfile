# Start with Voicevox engine
FROM voicevox/voicevox_engine:cpu-latest as voicevox

# Final image with Python for Gradio app
FROM python:3.11-slim

# Install system dependencies
RUN apt-get update && apt-get install -y \
    curl \
    wget \
    && rm -rf /var/lib/apt/lists/*

# Copy Voicevox engine from the builder stage
COPY --from=voicevox / /voicevox_engine/

# Set working directory
WORKDIR /app

# Copy app files
COPY app.py requirements.txt ./

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Expose ports
EXPOSE 50021 7860

# Create entrypoint script
RUN echo '#!/bin/bash\n\
cd /voicevox_engine && python run.py --host 0.0.0.0 --port 50021 &\n\
sleep 5\n\
cd /app && python -m gradio app.py\n\
' > /entrypoint.sh && chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
