"""Entry point on a server: gunicorn -c gunicorn.conf.py wsgi:app
Starts the background render worker inside the one web process (see gunicorn.conf.py)."""
from studio.app import create_app

app = create_app()
