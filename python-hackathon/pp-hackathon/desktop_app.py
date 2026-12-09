"""Open the audiobook maker in its own Windows desktop window."""

from importlib.util import find_spec
from pathlib import Path
import socket
import subprocess
import sys
import time
import webbrowser
from urllib.error import URLError
from urllib.request import urlopen


PROJECT_FOLDER = Path(__file__).resolve().parent
WEB_APP = PROJECT_FOLDER / "app.py"


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def wait_for_streamlit(server: subprocess.Popen, address: str, timeout: int = 60) -> bool:
    health_url = f"{address}/_stcore/health"
    finish_by = time.monotonic() + timeout
    while time.monotonic() < finish_by:
        if server.poll() is not None:
            return False
        try:
            with urlopen(health_url, timeout=1) as response:
                if response.status == 200:
                    return True
        except (OSError, URLError, TimeoutError):
            time.sleep(0.35)
    return False


def stop_server(server: subprocess.Popen) -> None:
    if server.poll() is None:
        server.terminate()
        try:
            server.wait(timeout=8)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=4)


def main() -> int:
    missing = [name for name in ("streamlit", "gtts", "edge_tts", "pypdf", "webview") if find_spec(name) is None]
    if missing:
        print("The audiobook desktop app needs its packages installed first.")
        print("Open this folder in VS Code and run: py -m pip install -r requirements.txt")
        input("Press Enter to close this window.")
        return 1

    port = find_free_port()
    address = f"http://127.0.0.1:{port}"
    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(WEB_APP),
        "--server.address=127.0.0.1",
        f"--server.port={port}",
        "--server.headless=true",
        "--browser.gatherUsageStats=false",
    ]
    server = subprocess.Popen(
        command,
        cwd=PROJECT_FOLDER,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )

    try:
        if not wait_for_streamlit(server, address):
            print("The audiobook interface could not start.")
            print("Install the packages with: py -m pip install -r requirements.txt")
            input("Press Enter to close this window.")
            return 1

        import webview

        print("Text to Audiobook Maker is open. Close the app window to stop it.")
        webview.create_window(
            "Text to Audiobook Maker",
            address,
            width=1280,
            height=880,
            min_size=(900, 650),
            background_color="#F7F9F7",
        )
        webview.start()
    except Exception as error:
        print(f"The desktop window could not open ({error}). Opening the app in your browser instead.")
        webbrowser.open(address)
        input("Press Enter in this window when you finish using the app.")
    finally:
        stop_server(server)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
