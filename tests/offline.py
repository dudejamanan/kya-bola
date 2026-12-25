"""Try the page without a Sarvam key: python -m tests.offline (scripted lecture, hummed voice)."""
import os
import threading

import uvicorn

os.environ.update(SARVAM_BASE="http://127.0.0.1:8099", SARVAM_API_KEY="test-key")
from app.server import app  # noqa: E402
from tests import fake_sarvam  # noqa: E402

if __name__ == "__main__":
    threading.Thread(target=lambda: uvicorn.run(fake_sarvam.app, port=8099, log_level="warning"), daemon=True).start()
    uvicorn.run(app, port=8001, log_level="warning")
