# One image for both modes. LIVE_MODE=0 (default): precomputed demo. LIVE_MODE=1: adds live mode; set LLM_BASE_URL,
# LLM_MODEL and LLM_API_KEY too. Port 7860 is what Hugging Face Docker Spaces expect.
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt requirements-live.txt ./
RUN pip install --no-cache-dir -r requirements-live.txt
COPY app ./app
COPY data ./data
ENV LIVE_MODE=0 PORT=7860
EXPOSE 7860
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
