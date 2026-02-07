from __future__ import annotations
import os
import sys
import traceback
import uvicorn


HOST = os.environ.get("TRACKSCRIBE_BACKEND_HOST", "127.0.0.1")
PORT = int(os.environ.get("TRACKSCRIBE_BACKEND_PORT", "5757"))


def main() -> None:
    try:
        import app.main  # noqa: F401
    except Exception as exc:  # pragma: no cover - diagnostic for frozen builds
        print("Failed to import app.main", file=sys.stderr)
        traceback.print_exc()
        raise
    uvicorn.run(
        "app.main:app",
        host=HOST,
        port=PORT,
        log_level=os.environ.get("TRACKSCRIBE_BACKEND_LOG_LEVEL", "info"),
    )


if __name__ == "__main__":
    main()
