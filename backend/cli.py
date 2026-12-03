from __future__ import annotations

import os
import uvicorn


def main() -> None:
    host = os.environ.get("ROLE_TRIAGE_HOST", "127.0.0.1")
    port = int(os.environ.get("ROLE_TRIAGE_PORT", "8000"))
    print(f"Starting Role Triage on http://{host}:{port}")
    uvicorn.run("backend.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
