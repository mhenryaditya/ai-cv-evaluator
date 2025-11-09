# celery_worker.py
import os
import sys
import logging
from dotenv import load_dotenv

# Ensure root path in sys.path
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.append(ROOT_DIR)

# Load .env file
ENV_PATH = os.path.join(ROOT_DIR, ".env")
if os.path.exists(ENV_PATH):
    load_dotenv(ENV_PATH)
else:
    print(f"Warning: .env not found at {ENV_PATH}")

# Import the Celery app
from app.tasks import celery

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s - %(message)s")
logger = logging.getLogger(__name__)
logger.info("Celery worker entrypoint loaded successfully.")

if __name__ == "__main__":
    celery.worker_main(["worker", "--loglevel=info", "-Q", "default"])
