FROM python:3.12-slim
WORKDIR /app
COPY egress_proxy.py .
ENV PYTHONUNBUFFERED=1
USER 65532:65532
EXPOSE 3128
CMD ["python", "egress_proxy.py"]
