import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REFERENCE = ROOT.parent / "media-intelligence"
EXPECTED_COMMIT = "9cf77b253f0bfa251db7ea087dd0001d744662f8"


def reference_commit():
    git = [
        "git",
        "-c",
        f"safe.directory={REFERENCE}",
        "--no-optional-locks",
        "-C",
        str(REFERENCE),
    ]
    commit = subprocess.check_output(git + ["rev-parse", "HEAD"], text=True).strip()
    changes = subprocess.check_output(git + ["status", "--porcelain"], text=True)
    if commit != EXPECTED_COMMIT or changes.strip():
        raise SystemExit("The reference checkout differs from the evaluated commit.")
    return commit


def package_versions():
    packages = {}
    for name in (
        "pydantic",
        "pytest",
        "jsonschema",
        "fastapi",
        "httpx",
        "alembic",
        "sqlalchemy",
        "psycopg",
        "starlette",
        "uvicorn",
    ):
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            packages[name] = None
    return packages


def source_hashes():
    paths = [
        *ROOT.glob("*.py"),
        *ROOT.glob("*.md"),
        *ROOT.glob("tests/*.py"),
        ROOT / "three_agencies.json",
        ROOT / "pytest.ini",
        ROOT / "Dockerfile",
        ROOT / "compose.yaml",
    ]
    return {
        str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(paths)
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", nargs="?", default="scenario", choices=["scenario", "model", "full"])
    args = parser.parse_args()
    commit = reference_commit()
    server = None
    if args.mode != "model":
        import psycopg

        url = os.environ.get("EVALUATION_DATABASE_URL")
        if not url:
            parser.error("Live evaluation requires EVALUATION_DATABASE_URL.")
        with psycopg.connect(url) as connection:
            server = connection.execute("SHOW server_version").fetchone()[0]
    started = datetime.now(timezone.utc)
    folder = ROOT / "results" / (started.strftime("%Y%m%dT%H%M%S%fZ") + "-" + args.mode)
    folder.mkdir(parents=True)
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "GIT_OPTIONAL_LOCKS": "0"}
    env["SCENARIO_REPORT"] = str(folder / "scenario.json")
    env["COMPARISON_REPORT"] = str(folder / "comparison.json")
    report = folder / "tests.xml"
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-p",
        "no:cacheprovider",
        "-v",
        "--tb=short",
        "--color=no",
        "--junitxml",
        str(report),
    ]
    if args.mode == "scenario":
        command.append("tests/test_three_agencies.py")
    if args.mode == "model":
        command.extend(["-m", "not live"])
    with (folder / "pytest.txt").open("w") as log:
        result = subprocess.run(
            command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT
        )
    print((folder / "pytest.txt").read_text())
    counts = {key: 0 for key in ("tests", "failures", "errors", "skipped")}
    if report.exists():
        for suite in ET.parse(report).getroot().iter("testsuite"):
            for key in counts:
                counts[key] += int(suite.get(key, 0))
    metadata = {
        "mode": args.mode,
        "started_utc": started.isoformat(),
        "reference": commit,
        "python": platform.python_version(),
        "system": platform.platform(),
        "packages": package_versions(),
        "postgresql_server": server,
        "evaluation_files_sha256": source_hashes(),
        "pytest_exit_code": result.returncode,
        "counts": counts,
        "excluded": ["H01", "H02", "H03"] if args.mode == "model" else [],
    }
    (folder / "environment.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(folder)
    return result.returncode or int(counts["tests"] == 0 or counts["skipped"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
