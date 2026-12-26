import os
import socket
import webbrowser
from threading import Timer

from waitress import create_server

from app import create_app

app = create_app()

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5001"))
    with socket.socket() as probe:
        probe.settimeout(0.5)
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            raise SystemExit(f"Port {port} is already in use. Set PORT to another local port.")
    server = create_server(app, host="127.0.0.1", port=port, threads=6,
                           max_request_body_size=app.config["MAX_CONTENT_LENGTH"])
    url = f"http://127.0.0.1:{port}"
    print(f"E-CommereceIQ listening at {url}", flush=True)
    if os.getenv("COMMERCEIQ_OPEN_BROWSER") == "1":
        Timer(0.5, webbrowser.open, args=(url,)).start()
    server.run()
