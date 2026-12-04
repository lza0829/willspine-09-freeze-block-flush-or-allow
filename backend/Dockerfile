FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
ENV WILLSPINE_DB=/data/willspine.db
EXPOSE 13700
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "13700"]
