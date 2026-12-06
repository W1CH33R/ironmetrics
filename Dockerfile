FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml requirements.txt ./
COPY ironmetrics ./ironmetrics
RUN python -m pip install --no-cache-dir .
COPY .streamlit ./.streamlit
COPY app.py training.jpg style.css ./
EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
