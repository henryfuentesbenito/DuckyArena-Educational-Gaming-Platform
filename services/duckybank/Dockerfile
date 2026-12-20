FROM python:3.12-slim
WORKDIR /bank
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
USER 10001
CMD ["sh","-c","python manage.py migrate --noinput && exec gunicorn --no-control-socket --workers 2 --bind 0.0.0.0:8000 wsgi:application"]
