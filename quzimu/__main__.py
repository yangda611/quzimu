import argparse
import os
import sys

import uvicorn

from .web import create_app


def main():
    parser = argparse.ArgumentParser(description="Run the private Quzimu workbench on this computer.")
    parser.add_argument("--host", default=os.getenv("QUZIMU_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("QUZIMU_PORT", "8765")))
    args = parser.parse_args()

    # Keep env in sync so create_app's TrustedHostMiddleware respects --host 0.0.0.0
    os.environ["QUZIMU_HOST"] = args.host
    os.environ["QUZIMU_PORT"] = str(args.port)

    app = create_app()
    config = uvicorn.Config(app, host=args.host, port=args.port)
    server = uvicorn.Server(config)

    def request_shutdown(exit_code=0):
        app.state.exit_code = int(exit_code)
        server.should_exit = True

    app.state.exit_code = 0
    app.state.request_shutdown = request_shutdown
    server.run()
    raise SystemExit(getattr(app.state, "exit_code", 0))


if __name__ == "__main__":
    main()

