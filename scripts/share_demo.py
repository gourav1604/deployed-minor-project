"""Share only the running GateScribe demo, and stop sharing with Ctrl+C."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "http://127.0.0.1:8124"
TOOLS = ROOT / ".git" / "gatescribe-tools" if (ROOT / ".git").is_dir() else ROOT / "backend/data/.cache"


def healthy(base):
    try:
        with build_opener(ProxyHandler({})).open(base + "/api/health", timeout=6) as response:
            health = json.loads(response.read(4096))
        return isinstance(health, dict) and health.get("service") == "gatescribe-college-demo" and health.get("status") == "ok"
    except (OSError, ValueError):
        return False


def verify_public(url, stopped):
    print("Tunnel assigned. Waiting for the public HTTPS address to respond...", flush=True)
    for attempt in range(30):
        if stopped.wait(4):
            return
        if healthy(url):
            print(f"Verified GateScribe link: {url}", flush=True)
            return
        if attempt == 9:
            print(f"Public address is still pending. Local backup: {ORIGIN}", flush=True)
    print("Could not verify the public link. Press Ctrl+C and retry later.", flush=True)


def pinggy_command():
    """Use a demo-only identity. Do not load the user's SSH keys or agent."""
    ssh, keygen = shutil.which("ssh"), shutil.which("ssh-keygen")
    if not ssh or not keygen:
        sys.exit("Install the OpenSSH client for the Pinggy fallback.")
    TOOLS.mkdir(parents=True, exist_ok=True)
    key = TOOLS / "pinggy-demo-id"
    if not key.exists():
        subprocess.run([keygen, "-q", "-t", "ed25519", "-N", "", "-C", "gatescribe-temp",
                        "-f", str(key)], check=True)
    return [ssh, "-T", "-n", "-F", os.devnull, "-o", "ConnectTimeout=15",
            "-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=30",
            "-o", "ServerAliveCountMax=3", "-o", "BatchMode=yes", "-o", "IdentityAgent=none",
            "-o", "IdentitiesOnly=yes", "-i", key.name, "-o", "UserKnownHostsFile=demo-known-hosts",
            "-o", "StrictHostKeyChecking=accept-new", "-R", "0:127.0.0.1:8124", "-p", "443",
            "demo@free.pinggy.io"]


def main():
    if sys.argv[1:] not in ([], ["--pinggy"]):
        sys.exit("Usage: python scripts/share_demo.py [--pinggy]")
    pinggy = "--pinggy" in sys.argv
    local_tool = TOOLS / "cloudflared.exe"
    tool = str(local_tool) if local_tool.is_file() else shutil.which("cloudflared")
    if not pinggy and not tool:
        sys.exit("Install cloudflared from https://developers.cloudflare.com/tunnel/downloads/ first.")
    if not healthy(ORIGIN):
        sys.exit("GateScribe not ready on port 8124. Run Start-GateScribe.cmd first. Nothing was shared.")
    print("Wait for the verified link. Press Ctrl+C to stop sharing.", flush=True)
    stopped = threading.Event()
    command = pinggy_command() if pinggy else [tool, "tunnel", "--no-autoupdate", "--url", ORIGIN]
    hostname = r"[a-z0-9-]+\.free\.pinggy\.net" if pinggy else r"[a-z0-9-]+\.trycloudflare\.com"
    process = subprocess.Popen(command, cwd=TOOLS if pinggy else ROOT,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    found = False
    try:
        if pinggy:
            (TOOLS / "pinggy.pid").write_text(str(process.pid), encoding="ascii")
        for line in process.stdout:
            match = re.search(r"https://" + hostname + r"(?=\s|$)", line)
            if match and not found:
                found = True
                threading.Thread(target=verify_public, args=(match[0], stopped), daemon=True).start()
            if " ERR " in line or (not found and "INF" not in line and "https://" not in line):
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
