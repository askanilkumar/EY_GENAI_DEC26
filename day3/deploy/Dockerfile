# Build from the EY_GENAI_DEC26 folder:   az acr build -r <acr> -t meridian-analyzer:v1 -f day3/deploy/Dockerfile .
FROM python:3.12-slim
WORKDIR /app
COPY day3/deploy/requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt
COPY _shared ./_shared
COPY day3/agentkit ./day3/agentkit
COPY day3/capstone/kitbase.py day3/capstone/harness.py ./day3/capstone/
COPY day3/capstone/p2_fin_statements ./day3/capstone/p2_fin_statements
COPY day3/deploy/api.py ./day3/deploy/api.py
ENV DEPLOY_ENV=aks PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "--app-dir", "day3/deploy", "api:app", "--host", "0.0.0.0", "--port", "8000"]
