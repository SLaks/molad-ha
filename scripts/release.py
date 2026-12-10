#!/usr/bin/env python3
"""Update or verify custom_components/molad/manifest.json for a release."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

VERSION_RE = re.compile(r"^\d+\.\d+\.\d+([a-zA-Z0-9.-]+)?$")
WHEEL_REQ_RE = re.compile(
    r"^https://[^/\s]+/[^/\s]+/[^/\s]+/releases/download/v([^/\s]+)/molad-\1-py3-none-any\.whl#molad==\1$"
)


def normalize_version(raw: str) -> str:
    version = raw.strip()
    if version.startswith("v"):
        version = version[1:]
    if "+" in version or not VERSION_RE.match(version):
        raise ValueError(
            f"Invalid version {raw!r}: expected X.Y.Z (optional prerelease, no '+')"
        )
    return version


def fetch_molad_release(molad_repo: str, molad_version: str) -> tuple[str, str]:
    if molad_version == "latest":
        api_path = f"repos/{molad_repo}/releases/latest"
    else:
        norm = normalize_version(molad_version)
        api_path = f"repos/{molad_repo}/releases/tags/v{norm}"
    api_url = f"https://api.github.com/{api_path}"

    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "molad-ha-release-script",
    }
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(api_url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            release = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", errors="replace")
        if not token and err.code in (403, 429) and shutil.which("gh"):
            try:
                out = subprocess.check_output(
                    ["gh", "api", api_path],
                    text=True,
                    stderr=subprocess.PIPE,
                )
                release = json.loads(out)
            except subprocess.CalledProcessError as gh_err:
                raise RuntimeError(
                    f"GitHub API error ({err.code}) fetching {api_url} and gh fallback failed: {gh_err.stderr.strip()}"
                ) from err
        else:
            raise RuntimeError(
                f"GitHub API error ({err.code}) fetching {api_url}: {body}"
            ) from err

    tag_name = release.get("tag_name", "")
    if not tag_name:
        raise RuntimeError(f"Release response from {api_url} missing tag_name")
    resolved_version = normalize_version(tag_name)
    expected_wheel = f"molad-{resolved_version}-py3-none-any.whl"

    wheel_url = None
    for asset in release.get("assets", []):
        if asset.get("name") == expected_wheel:
            wheel_url = asset.get("browser_download_url")
            break

    if not wheel_url:
        asset_names = [a.get("name") for a in release.get("assets", [])]
        raise RuntimeError(
            f"Release {tag_name} in {molad_repo} does not contain wheel asset "
            f"{expected_wheel!r} (found: {asset_names})"
        )

    requirement = f"{wheel_url}#molad=={resolved_version}"
    return resolved_version, requirement


def sort_manifest_dict(data: dict) -> dict:
    """Sort manifest keys as hassfest requires: domain, name, then alphabetical."""
    ordered: dict = {}
    for key in ("domain", "name"):
        if key in data:
            ordered[key] = data[key]
    for key in sorted(k for k in data if k not in ("domain", "name")):
        ordered[key] = data[key]
    return ordered


def load_manifest_with_style(manifest_path: Path) -> tuple[dict, str, bool]:
    raw = manifest_path.read_bytes()
    newline = "\r\n" if b"\r\n" in raw else "\n"
    trailing_newline = raw.endswith(b"\n")
    data = json.loads(raw.decode("utf-8"))
    return data, newline, trailing_newline


def dump_manifest_with_style(
    manifest_path: Path, data: dict, newline: str, trailing_newline: bool
) -> None:
    sorted_data = sort_manifest_dict(data)
    rendered = json.dumps(sorted_data, indent=2)
    if newline == "\r\n":
        rendered = rendered.replace("\n", "\r\n")
    if trailing_newline:
        rendered += newline
    manifest_path.write_bytes(rendered.encode("utf-8"))


def write_github_output(version: str, molad_version: str, molad_requirement: str) -> None:
    output_file = os.environ.get("GITHUB_OUTPUT")
    if output_file:
        with Path(output_file).open("a", encoding="utf-8") as fh:
            fh.write(f"version={version}\n")
            fh.write(f"molad_version={molad_version}\n")
            fh.write(f"molad_requirement={molad_requirement}\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--version",
        required=True,
        help="Integration version to release (e.g. 0.7.0 or v0.7.0)",
    )
    parser.add_argument(
        "--molad-repo",
        default="SLaks/molad",
        help="GitHub owner/repo for the molad dependency fork",
    )
    parser.add_argument(
        "--molad-version",
        default="latest",
        help="Version of the molad dependency to pin (e.g. 0.1.0 or 'latest')",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("custom_components/molad/manifest.json"),
        help="Path to integration manifest.json",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify manifest.json matches --version and a valid wheel URL without modifying",
    )
    args = parser.parse_args(argv)

    try:
        version = normalize_version(args.version)
        data, newline, trailing_newline = load_manifest_with_style(args.manifest)

        if args.check:
            current_version = data.get("version")
            if current_version != version:
                raise ValueError(
                    f"{args.manifest} has version {current_version!r}, expected {version!r}"
                )
            reqs = data.get("requirements", [])
            matched_req = None
            matched_molad_ver = None
            for req in reqs:
                m = WHEEL_REQ_RE.match(req)
                if m:
                    matched_req = req
                    matched_molad_ver = m.group(1)
                    break
            if not matched_req or not matched_molad_ver:
                raise ValueError(
                    f"{args.manifest} requirements {reqs!r} do not contain a pinned "
                    "GitHub release wheel URL (<wheel_url>#molad==<version>)"
                )
            if args.molad_version != "latest":
                expected_molad_ver = normalize_version(args.molad_version)
                if matched_molad_ver != expected_molad_ver:
                    raise ValueError(
                        f"{args.manifest} pins molad=={matched_molad_ver}, expected {expected_molad_ver}"
                    )
            molad_version = matched_molad_ver
            molad_requirement = matched_req
        else:
            molad_version, molad_requirement = fetch_molad_release(
                args.molad_repo, args.molad_version
            )
            data["version"] = version
            data["requirements"] = [molad_requirement]
            dump_manifest_with_style(args.manifest, data, newline, trailing_newline)
    except (ValueError, RuntimeError) as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1

    write_github_output(version, molad_version, molad_requirement)
    verb = "Verified" if args.check else "Updated"
    print(f"{verb} {args.manifest}: version={version}, requirement={molad_requirement}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
