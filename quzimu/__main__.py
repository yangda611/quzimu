import argparse
import os

import uvicorn


def main():
    parser = argparse.ArgumentParser(description="Run the private Quzimu workbench on this computer.")
    parser.add_argument("--host", default=os.getenv("QUZIMU_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("QUZIMU_PORT", "8765")))
    args = parser.parse_args()
    uvicorn.run("quzimu.web:create_app", factory=True, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
