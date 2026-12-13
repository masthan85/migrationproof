"""Playwright-only server. No provider, network checkout or shared writes."""

import os
import tempfile
import time
from pathlib import Path

import uvicorn

from migrationproof import studio, studio_engine


def main():
    os.environ.pop("SIE_API_KEY", None)
    with tempfile.TemporaryDirectory() as tmp:
        studio_engine.WORK = Path(tmp)
        studio.TOKEN = os.environ["STUDIO_TEST_SESSION"]
        original = studio_engine.execute

        def execute(req, parent, proposal, emit):
            if req.kind == "apply" and not req.approve:
                time.sleep(1.5)
                return original(req, parent, proposal, emit)
            raise AssertionError("Only refusal is enabled in browser tests")

        studio_engine.execute = execute
        uvicorn.run(studio.app, host="127.0.0.1", port=8765, access_log=False)


if __name__ == "__main__":
    main()
