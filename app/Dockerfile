# UI container: Streamlit app that calls the API service.
FROM python:3.12-slim

WORKDIR /app
RUN pip install --no-cache-dir streamlit==1.67.0
COPY app.py .

EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--browser.gatherUsageStats=false"]
