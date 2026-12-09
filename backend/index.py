"""The backend's entry point, used by Vercel and on a laptop.

Vercel finds the `app` below by itself and serves it. Locally:

    uvicorn index:app --reload --port 8000
"""

from app.api import create_app

app = create_app()
