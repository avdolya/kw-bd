FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --system --no-create-home shop
USER shop
CMD ["uvicorn", "main:main_app", "--host", "0.0.0.0", "--port", "8000"]
