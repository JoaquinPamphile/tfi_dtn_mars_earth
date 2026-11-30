FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/backend

COPY explorer/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend ./backend
COPY explorer/*.py ./
COPY explorer/catalog.json ./
COPY explorer/.streamlit ./.streamlit

EXPOSE 8501
CMD ["streamlit", "run", "app.py"]
