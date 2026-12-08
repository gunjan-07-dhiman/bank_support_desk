"""AWS Lambda entry point. API Gateway → Mangum → FastAPI.

The app is built once per cold start, so the database connection, the boto3
clients and the FAQ are reused across requests.
"""

from mangum import Mangum

from app.main import create_app

handler = Mangum(create_app(), lifespan="off")
