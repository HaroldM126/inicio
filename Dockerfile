FROM python:3.11-slim

WORKDIR /app

COPY src/requirements-web.txt ./requirements.txt
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY src/main.py src/web.py src/demo.html ./

CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT:-10000} --access-logfile - --access-logformat '%(m)s %(U)s %(s)s %(D)s' web:application"]
