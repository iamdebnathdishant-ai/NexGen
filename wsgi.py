"""
Production WSGI entry point for NexGen – Online Examination Platform.

Usage (Linux / macOS / Cloud PaaS with Gunicorn):
    gunicorn wsgi:app --bind 0.0.0.0:8000 --workers 2 --threads 4

Usage (Windows / Cross-Platform with Waitress):
    waitress-serve --listen=0.0.0.0:8000 wsgi:app
"""
from app import create_app

app = create_app()
application = app

if __name__ == '__main__':
    app.run()
