#!/usr/bin/env python3
"""Simple helper to store the MVSEP API token in .env so it can be auto-loaded."""

from __future__ import annotations

from pathlib import Path

ENV_KEY = "MVSEP_API_TOKEN"


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    env_path = repo_root / ".env"
    cache_path = Path.home() / ".cache" / "umbo-gumbo-track-scribe" / "secrets" / "mvsep_api_token.txt"

    token = input("Paste MVSEP API token: ").strip()
    if not token:
        print("No token entered; leaving .env unchanged.")
        return

    lines: list[str] = []
    if env_path.exists():
        for raw in env_path.read_text(encoding="utf-8").splitlines():
            if not raw.startswith(f"{ENV_KEY}="):
                lines.append(raw)
    lines.append(f"{ENV_KEY}={token}")

    env_path.write_text("\n".join(line for line in lines if line.strip()) + "\n", encoding="utf-8")

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(token + "\n", encoding="utf-8")

    print(f"Saved {ENV_KEY} to {env_path} and {cache_path}.")


if __name__ == "__main__":
    main()
