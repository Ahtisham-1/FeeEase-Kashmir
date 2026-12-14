# 1. Start from an official, lightweight python:3.14-slim image
FROM python:3.14-slim

# 2. Set the working directory inside the container to /app
WORKDIR /app

# 3. Copy dependencies list and install them
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 4. Copy all the backend code into /app
COPY . .

# 5. Expose port 8000
EXPOSE 8000

# 6. Upgrade database schema before starting the server on $PORT (default 8000)
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]