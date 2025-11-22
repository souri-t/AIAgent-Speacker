FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY . /app
EXPOSE 5002
# docker-compose でボリュームマウントされるため、/app/agent_service/worker.py として実行
CMD ["python", "-m", "agent_service.worker"]
