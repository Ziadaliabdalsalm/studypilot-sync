FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements-mcp.txt .
RUN pip install --no-cache-dir -r requirements-mcp.txt
COPY mcp_server.py auth0_jwt.py ./
EXPOSE 3001
CMD ["python", "mcp_server.py"]
