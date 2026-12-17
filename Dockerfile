FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN mkdir -p /app/runtime
EXPOSE 8501
ENV STREAMLIT_SERVER_ADDRESS=0.0.0.0
ENV STREAMLIT_SERVER_HEADLESS=true
ENV SMARTSUPPORT_DB_PATH=/app/runtime/smartsupport.db
CMD ["streamlit", "run", "main.py", "--server.address=0.0.0.0", "--server.port=8501"]
