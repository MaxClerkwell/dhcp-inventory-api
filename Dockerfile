FROM python:3.12-slim

# No build tools needed; wheels cover every dependency.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# The service only ever reads; give it an unprivileged user and expect the
# DHCP state to be bind-mounted read-only at /data.
RUN useradd --system --uid 10001 --no-create-home inventory
USER inventory

EXPOSE 8000

# Probe the address the service actually listens on: with host networking
# BIND_HOST is not 127.0.0.1, and a hardcoded loopback check reports a
# perfectly healthy container as unhealthy.
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s \
    CMD python -c "import os,sys,urllib.request; h=os.environ.get('BIND_HOST','127.0.0.1'); h='127.0.0.1' if h=='0.0.0.0' else h; p=os.environ.get('BIND_PORT','8000'); sys.exit(0 if urllib.request.urlopen(f'http://{h}:{p}/health',timeout=2).status==200 else 1)"

# BIND_HOST matters when the container shares the host network namespace,
# which it must do to read the real ARP table: bind to one address instead
# of every interface the router has.
ENV BIND_HOST=0.0.0.0 BIND_PORT=8000
CMD ["sh", "-c", "exec uvicorn app.main:app --host \"$BIND_HOST\" --port \"$BIND_PORT\""]
