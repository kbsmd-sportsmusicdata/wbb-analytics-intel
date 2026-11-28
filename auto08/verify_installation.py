"""Read-only installation and original-fixture checks; never creates release state."""
import hashlib
import json
import re
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
V02_SHA256 = "490fd208b00d3b967411f6245db72f171c43550f62659418e8875a46e3de867e"


def verify(root=ROOT):
    root = Path(root).resolve()
    manifest = json.loads((root / "auto08/installation_manifest.json").read_text())
    errors = []
    workflows = {p.name for p in (root / ".github/workflows").glob("*")
                 if p.suffix.lower() in (".yml", ".yaml")}
    if workflows != {"wbb-parity-only.yml", "wbb-promote-manual.yml"}:
        errors.append("UNREVIEWED_WORKFLOW_INVENTORY")
    for name in workflows:
        body = (root / '.github/workflows' / name).read_text()
        event_block = body.split('\non:', 1)[-1].split('\npermissions:', 1)[0]
        if re.findall(r'^  ([a-z_]+):', event_block, re.M) != ['workflow_dispatch']:
            errors.append('AUTOMATIC_OR_UNKNOWN_WORKFLOW_EVENT: ' + name)
    for name, expected in manifest.items():
        p = root / name
        if not p.resolve().is_relative_to(root) or p.is_symlink():
            errors.append("UNSAFE_INSTALLATION_PATH: " + name)
        elif not p.is_file():
            errors.append("MISSING_INSTALLATION_FILE: " + name)
        elif hashlib.sha256(p.read_bytes()).hexdigest() != expected:
            errors.append("INSTALLATION_HASH_MISMATCH: " + name)
    fixture = root / "fixtures/v02.zip"
    if not fixture.is_file():
        errors.append("MISSING_ACCEPTED_V02_FIXTURE: fixtures/v02.zip")
    elif fixture.is_symlink() or hashlib.sha256(fixture.read_bytes()).hexdigest() != V02_SHA256:
        errors.append("ACCEPTED_V02_ARCHIVE_HASH_MISMATCH")
    else:
        with zipfile.ZipFile(fixture) as z:
            names = z.namelist()
            prefix = names[0].split("/")[0] + "/"
            m = json.loads(z.read(prefix + "package_manifest.json"))
            if set(names) != {prefix + k for k in m} | {prefix + "package_manifest.json"}:
                errors.append("ACCEPTED_V02_INVENTORY_MISMATCH")
            if not all(hashlib.sha256(z.read(prefix + k)).hexdigest() == v for k, v in m.items()):
                errors.append("ACCEPTED_V02_CONTENT_MISMATCH")
    return {"status": "BLOCKED" if errors else "INSTALLATION_FIXTURES_PASS",
            "installation_files_checked": len(manifest), "errors": errors,
            "expected_v02_sha256": V02_SHA256,
            "production_authorized": False, "combined_denominator_authorized": False}


if __name__ == "__main__":
    try:
        result = verify()
    except Exception as exc:
        result = {"status": "BLOCKED", "errors": [type(exc).__name__ + ": " + str(exc)]}
    print(json.dumps(result, indent=2, sort_keys=True))
    sys.exit(0 if result["status"] == "INSTALLATION_FIXTURES_PASS" else 2)
