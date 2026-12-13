"""Gunicorn settings for hosting (Render). Run: gunicorn -c gunicorn.conf.py wsgi:app

One process only: the background worker that makes videos is a thread inside it, and the database is a single
SQLite file on the disk. Threads let pages keep answering while a video renders.
"""
import os

bind = f"0.0.0.0:{os.environ.get('PORT', '10000')}"
workers = 1
threads = 8
timeout = 180            # seconds a single request may take (uploads on slow connections)
graceful_timeout = 30
preload_app = False      # the worker thread must start inside the serving process, not before the fork
accesslog = "-"
errorlog = "-"
