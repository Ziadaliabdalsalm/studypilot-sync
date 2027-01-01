FROM mcr.microsoft.com/playwright/python:v1.66.0-noble

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    HOME=/home/pwuser

COPY requirements.txt requirements-mcp.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-mcp.txt

RUN id -u pwuser >/dev/null 2>&1 || adduser --disabled-password --gecos "" pwuser
COPY --chown=pwuser:pwuser . .
RUN chmod -R a+rX /ms-playwright
USER pwuser

EXPOSE 10000
CMD ["python", "start_render.py"]
