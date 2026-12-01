"""Offline live-mode build from reviewed CDK outputs. Never uploads or calls AWS."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def https_origin(value, host_pattern):
    if not isinstance(value, str):
        raise ValueError("Missing HTTPS origin")
    u = urlsplit(value)
    if (u.scheme != "https" or not re.fullmatch(host_pattern, u.netloc)
            or u.path not in ("", "/") or u.query or u.fragment):
        raise ValueError("Unexpected HTTPS origin in deployment outputs")
    return f"https://{u.netloc}"


def live_env(outputs):
    api = https_origin(outputs.get("ApiUrl"), r"[a-z0-9]+\.execute-api\.us-east-1\.amazonaws\.com")
    auth = https_origin(outputs.get("CognitoUrl"), r"[a-z0-9-]+\.auth\.us-east-1\.amazoncognito\.com")
    website = https_origin(outputs.get("WebsiteUrl"), r"[a-z0-9]+\.cloudfront\.net")
    client = outputs.get("SpaClientId")
    if not isinstance(client, str) or not re.fullmatch(r"[a-zA-Z0-9]{1,128}", client):
        raise ValueError("Missing or malformed public Cognito client ID")
    return {"VITE_MODE": "live", "VITE_API_URL": api, "VITE_COGNITO_URL": auth, "VITE_CLIENT_ID": client}, website


def verify_release(out):
    # Vite copies public files automatically. Strip synthetic demo data locally.
    (out / "demo-data.json").unlink(missing_ok=True)
    for p in out.rglob("*"):
        if p.is_symlink():
            raise ValueError("Unexpected symlink in release output")
        if p.is_file():
            rel = p.relative_to(out)
            if str(rel.as_posix()) in {"index.html", "novamind-logo.png"}:
                continue
            if len(rel.parts) != 2 or rel.parts[0] != "assets" or p.suffix not in {".js", ".css"}:
                raise ValueError(f"Unexpected release file: {rel}")
    if not (out / "index.html").is_file() or not (out / "novamind-logo.png").is_file():
        raise ValueError("Required website assets are missing")
    if not list((out / "assets").glob("*.js")):
        raise ValueError("Frontend bundle missing")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--outputs", type=Path, required=True, help="Reviewed CDK outputs JSON")
    args = p.parse_args()
    outputs = json.loads(args.outputs.read_text(encoding="utf-8-sig"))["novamind-retail-dev"]
    env, website = live_env(outputs)
    # New isolated output directory; local demo build and .env files unchanged.
    builds = ROOT / "_audit" / "builds"
    builds.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix="live-frontend-", dir=builds))
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise SystemExit("npm not found")
    subprocess.run([npm, "run", "build", "--", "--outDir", str(out)],
                   cwd=ROOT / "frontend", env={**os.environ, **env}, check=True)
    verify_release(out)
    print(f"LIVE BUILD READY: {out}")
    print(f"Target website: {website}")
    print("LOCAL ONLY: no publication or AWS operation performed")


if __name__ == "__main__":
    main()
