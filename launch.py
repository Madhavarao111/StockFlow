"""Run the portable build on an available local port."""
import socket
import uvicorn
from app import app

if __name__ == "__main__":
    with socket.socket() as listener:
        try:
            listener.bind(("127.0.0.1", 8016))
        except OSError:
            listener.bind(("127.0.0.1", 0))
        print(f"\nStockFlow   http://127.0.0.1:{listener.getsockname()[1]}/")
        print("Keep this window open. Press Ctrl+C to stop.\n")
        try:
            uvicorn.Server(uvicorn.Config(app, log_level="warning")).run(sockets=[listener])
        except KeyboardInterrupt:
            pass
