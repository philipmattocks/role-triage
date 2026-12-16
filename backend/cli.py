from __future__ import annotations

import argparse
import os
import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Role Triage local web app")
    parser.add_argument(
        "--profile",
        default=None,
        help="Optional profile name inside profiles/<name> (sets ROLE_TRIAGE_PROFILE)",
    )
    parser.add_argument(
        "--host",
        default=None,
        help="Bind host (defaults to ROLE_TRIAGE_HOST or 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="Bind port (defaults to ROLE_TRIAGE_PORT or 8000)",
    )
    args = parser.parse_args()

    if args.profile:
        os.environ["ROLE_TRIAGE_PROFILE"] = args.profile

    host = args.host or os.environ.get("ROLE_TRIAGE_HOST", "127.0.0.1")
    port = args.port or int(os.environ.get("ROLE_TRIAGE_PORT", "8000"))
    profile = os.environ.get("ROLE_TRIAGE_PROFILE", "").strip()
    label = f" (profile: {profile})" if profile else ""
    print(f"Starting Role Triage{label} on http://{host}:{port}")
    uvicorn.run("backend.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
