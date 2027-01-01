FROM mcr.microsoft.com/playwright/python:v1.66.0-noble

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

COPY requirements.txt requirements-mcp.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-mcp.txt

COPY --chown=pwuser:pwuser . .
RUN chown -R pwuser:pwuser /app
USER pwuser
EXPOSE 10000

CMD ["python", "start_render.py"]
