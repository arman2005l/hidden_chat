FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# کاربر غیر root؛ پوشه‌ی data برای دیتابیس قابل‌نوشتنه
RUN useradd --create-home --uid 10001 bat \
    && mkdir -p /app/data \
    && chown -R bat:bat /app
USER bat

CMD ["python", "run.py"]
