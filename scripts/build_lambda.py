from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
OUT = BUILD / "lambda"

PACKAGES = {
    "boto3", "botocore", "s3transfer",
    "jmespath", "urllib3", "python-dateutil", "six"
}


def main():
    BUILD.mkdir(exist_ok=True)

    lines = (ROOT / "agent/requirements.lock").read_text(
        encoding="utf-8"
    ).splitlines()

    blocks = {}

    for i, line in enumerate(lines):
        name = line.split("==", 1)[0]

        if name not in PACKAGES:
            continue

        block = [line]
        j = i

        while lines[j].rstrip().endswith("\\"):
            j += 1
            block.append(lines[j])

        text = "\n".join(block)
        assert "--hash=" in text, name
        blocks[name] = text

    assert blocks.keys() == PACKAGES, "Missing locked dependencies"

    with tempfile.TemporaryDirectory(dir=BUILD) as temp:
        stage = Path(temp) / "lambda"
        lock = Path(temp) / "requirements.lock"

        lock.write_text(
            "\n".join(blocks[k] for k in sorted(blocks)) + "\n",
            encoding="utf-8"
        )

        shutil.copytree(
            ROOT / "src", stage,
            ignore=shutil.ignore_patterns(
                "__pycache__", "*.pyc", "*.egg-info", ".env*"
            )
        )

        uv = shutil.which("uv")
        assert uv, "uv not found"

        subprocess.run([
            uv, "pip", "install",
            "--target", str(stage),
            "--python-platform", "aarch64-manylinux2014",
            "--python-version", "3.13",
            "--only-binary=:all:",
            "--require-hashes",
            "-r", str(lock)
        ], check=True)

        validation = r"""
import sys
import json
from pathlib import Path
from datetime import datetime, timezone

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))

import boto3
import botocore
from botocore.serialize import create_serializer

assert boto3.__version__ == "1.44.16"
assert botocore.__version__ == "1.44.16"

assert Path(boto3.__file__).resolve().is_relative_to(root)
assert Path(botocore.__file__).resolve().is_relative_to(root)

client = boto3.client(
    "bedrock-agentcore",
    region_name="us-east-1",
    aws_access_key_id="offline",
    aws_secret_access_key="offline"
)

model = client.meta.service_model
operation = model.operation_model("CreateEvent")
members = operation.input_shape.members

assert "extractionMode" in members
assert "SKIP" in members["extractionMode"].enum

scope = {
    "memoryId": "testmemory-1234567890",
    "actorId": "retail-" + "a" * 64,
    "sessionId": "preferences-v1"
}

serializer = create_serializer(model.metadata["protocol"])

request = serializer.serialize_to_request({
    **scope,
    "eventTimestamp": datetime.now(timezone.utc),
    "extractionMode": "SKIP",
    "payload": [{
        "conversational": {
            "role": "USER",
            "content": {
                "text": json.dumps({
                    "schema": "retail-preferences-v1",
                    "preferences": {
                        "language": "hi",
                        "detail": "brief"
                    }
                })
            }
        }
    }]
}, operation)

assert json.loads(request["body"])["extractionMode"] == "SKIP"

serializer.serialize_to_request({
    **scope,
    "includePayloads": True,
    "maxResults": 20
}, model.operation_model("ListEvents"))

print("PACKAGED BOTO3:", boto3.__version__)
print("PACKAGED BOTOCORE:", botocore.__version__)
print("CREATE EVENT SERIALIZATION: PASS")
print("LIST EVENTS SERIALIZATION: PASS")
print("EXTRACTION MODE SKIP: VERIFIED")
print("NO AWS REQUESTS MADE")
"""

        subprocess.run([
            sys.executable, "-I", "-S", "-B",
            "-c", validation, str(stage)
        ], check=True)

        for cache in stage.rglob("__pycache__"):
            shutil.rmtree(cache, ignore_errors=True)

        if OUT.exists():
            shutil.rmtree(OUT)

        stage.rename(OUT)

    size = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file())

    print("LAMBDA PACKAGE:", OUT)
    print("UNCOMPRESSED SIZE:", round(size / 1e6, 2), "MB")


if __name__ == "__main__":
    main()
