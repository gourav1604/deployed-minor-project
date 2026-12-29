"""Share only the running GateScribe demo, and stop sharing with Ctrl+C."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "http://127.0.0.1:8124"


def healthy(base):
    try:
        with build_opener(ProxyHandler({})).open(base + "/api/health", timeout=6) as response:
            health = json.loads(response.read(4096))
        return isinstance(health, dict) and health.get("service") == "gatescribe-college-demo" and health.get("status") == "ok"
    except (OSError, ValueError):
        return False


def verify_public(url, stopped):
    print("Cloudflare connected. Waiting for the public HTTPS address to respond...", flush=True)
    for attempt in range(30):
        if stopped.wait(4):
            return
        if healthy(url):
            print(f"Verified GateScribe link: {url}", flush=True)
            return
        if attempt == 9:
            print(f"Public address is still pending. Local backup: {ORIGIN}", flush=True)
    print("Could not verify the public link. Press Ctrl+C and retry later.", flush=True)


def main():
    local_tool = ROOT / ".git" / "gatescribe-tools" / "cloudflared.exe"
    tool = str(local_tool) if local_tool.is_file() else shutil.which("cloudflared")
    if not tool:
        sys.exit("Install cloudflared from https://developers.cloudflare.com/tunnel/downloads/ first.")
    if not healthy(ORIGIN):
        sys.exit("GateScribe not ready on port 8124. Run Start-GateScribe.cmd first. Nothing was shared.")
    print("Wait for the verified link. Press Ctrl+C to stop sharing.", flush=True)
    stopped = threading.Event()
    process = subprocess.Popen(
        [tool, "tunnel", "--no-autoupdate", "--url", ORIGIN], cwd=ROOT,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    found = False
    try:
        for line in process.stdout:
            match = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com\b", line)
            if match and not found:
                found = True
                threading.Thread(target=verify_public, args=(match[0], stopped), daemon=True).start()
            if " ERR " in line or not found and "INF" not in line:
                print(line.rstrip(), flush=True)
        return process.wait()
    except KeyboardInterrupt:
        return 0
    finally:
        stopped.set()
        if process.poll() is None:
            process.terminate()
            process.wait()


if __name__ == "__main__":
    sys.exit(main())
