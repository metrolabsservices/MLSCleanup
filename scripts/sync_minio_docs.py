"""Sync raw and organized employee documents with MinIO (s3.kodelipy.com).

Subcommands:
  pull-hrms    Download all objects from MINIO_SOURCE_BUCKET (metrolabshrms)
               into docs/raw_docs/HRMS Metrolabs docs/.
  upload-docs  Ensure MINIO_TARGET_BUCKET (mlscleanup-docs) exists with an
               anonymous read-only (GetObject) bucket policy, then upload
               docs/raw_docs/ and docs/employee_docs/ preserving paths.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from minio import Minio

ROOT_DIR = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT_DIR / "docs"
RAW_DOCS_DIR = DOCS_DIR / "raw_docs"
EMP_DOCS_DIR = DOCS_DIR / "employee_docs"
HRMS_LOCAL_DIR = RAW_DOCS_DIR / "HRMS Metrolabs docs"


def load_env(env_path: Path) -> None:
    """Load simple KEY=VALUE pairs from .env into os.environ if unset."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip())


def get_client() -> Minio:
    load_env(ROOT_DIR / ".env")
    endpoint = os.environ.get("MINIO_ENDPOINT", "s3.kodelipy.com")
    access_key = os.environ["MINIO_ACCESS_KEY"]
    secret_key = os.environ["MINIO_SECRET_KEY"]
    secure = os.environ.get("MINIO_SECURE", "true").lower() == "true"
    return Minio(endpoint, access_key=access_key, secret_key=secret_key, secure=secure)


def ensure_readonly_download_policy(client: Minio, bucket: str) -> None:
    """Create bucket if missing and apply anonymous GetObject-only policy."""
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)
        print(f"Created bucket: {bucket}")
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"AWS": ["*"]},
                "Action": ["s3:GetObject"],
                "Resource": [f"arn:aws:s3:::{bucket}/*"],
            }
        ],
    }
    client.set_bucket_policy(bucket, json.dumps(policy))
    print(f"Applied anonymous read-only (GetObject) policy to bucket: {bucket}")


def pull_hrms(client: Minio, source_bucket: str) -> None:
    """Download all objects from metrolabshrms into docs/raw_docs/HRMS Metrolabs docs/."""
    HRMS_LOCAL_DIR.mkdir(parents=True, exist_ok=True)
    objs = [
        o for o in client.list_objects(source_bucket, recursive=True)
        if not o.is_dir and not o.object_name.endswith("/")
    ]
    downloaded = 0
    skipped = 0
    for obj in objs:
        dest = HRMS_LOCAL_DIR / Path(obj.object_name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() and dest.stat().st_size == obj.size:
            skipped += 1
            continue
        client.fget_object(source_bucket, obj.object_name, str(dest))
        downloaded += 1
    print(
        f"Pulled {source_bucket} -> {HRMS_LOCAL_DIR}: "
        f"{downloaded} downloaded, {skipped} already up-to-date, {len(objs)} total."
    )


def _guess_content_type(path: Path) -> str:
    ctype, _ = mimetypes.guess_type(str(path))
    if ctype:
        return ctype
    ext = path.suffix.lower()
    if ext == ".pdf":
        return "application/pdf"
    if ext == ".docx":
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if ext == ".doc":
        return "application/msword"
    if ext == ".xlsx":
        return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    if ext == ".xls":
        return "application/vnd.ms-excel"
    return "application/octet-stream"


def upload_docs(client: Minio, target_bucket: str, workers: int = 8) -> None:
    """Upload docs/raw_docs/ and docs/employee_docs/ to target_bucket."""
    ensure_readonly_download_policy(client, target_bucket)

    existing_sizes: dict[str, int] = {}
    for obj in client.list_objects(target_bucket, recursive=True):
        if not obj.is_dir:
            existing_sizes[obj.object_name] = obj.size

    tasks: list[tuple[Path, str]] = []
    for base_dir, prefix in [(RAW_DOCS_DIR, "raw_docs"), (EMP_DOCS_DIR, "employee_docs")]:
        if not base_dir.exists():
            continue
        for file_path in base_dir.rglob("*"):
            if not file_path.is_file():
                continue
            rel = file_path.relative_to(base_dir).as_posix()
            key = f"{prefix}/{rel}"
            if existing_sizes.get(key) == file_path.stat().st_size:
                continue
            tasks.append((file_path, key))

    already_ok = (
        sum(1 for d in (RAW_DOCS_DIR, EMP_DOCS_DIR) if d.exists() for p in d.rglob("*") if p.is_file())
        - len(tasks)
    )
    print(f"Uploading {len(tasks)} files to {target_bucket} ({already_ok} already up-to-date)...")

    uploaded = 0
    errors: list[tuple[str, str]] = []

    def _upload_one(item: tuple[Path, str]) -> str:
        local_path, obj_key = item
        client.fput_object(
            target_bucket,
            obj_key,
            str(local_path),
            content_type=_guess_content_type(local_path),
        )
        return obj_key

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_upload_one, t) for t in tasks]
        for fut in as_completed(futures):
            try:
                fut.result()
                uploaded += 1
                if uploaded % 250 == 0:
                    print(f"  uploaded {uploaded}/{len(tasks)}...")
            except Exception as exc:  # noqa: BLE001
                errors.append(("upload", str(exc)))

    print(f"Upload complete: {uploaded} uploaded, {already_ok} skipped, {len(errors)} errors.")
    if errors:
        for _, msg in errors[:10]:
            print("  ERROR:", msg)
        raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync MLSCleanup docs with MinIO.")
    parser.add_argument("action", choices=["pull-hrms", "upload-docs"])
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    client = get_client()
    if args.action == "pull-hrms":
        pull_hrms(client, os.environ.get("MINIO_SOURCE_BUCKET", "metrolabshrms"))
    elif args.action == "upload-docs":
        upload_docs(
            client,
            os.environ.get("MINIO_TARGET_BUCKET", "mlscleanup-docs"),
            workers=args.workers,
        )


if __name__ == "__main__":
    main()
