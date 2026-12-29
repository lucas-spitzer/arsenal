"""Run locally with the API environment. Never place the checkout inside Arsenal."""

import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from app.mathesys.content import BUCKET, Style
from PIL import Image

NAME = "Sky High Academy"
SLUG = "sky-high-academy"
REQUIRED = (
    "logos/logo.png",
    "diagram.png",
    "panels.png",
    "table.png",
    "direct/atmosphere.png",
)


def inventory(checkout):
    root = (checkout / "dashboard/pipelines/intellex/reference").resolve()
    icons = sorted((root / "icons").rglob("*.png"))
    if not icons:
        raise ValueError("Missing icon collection.")
    assets = {}
    for path in [*(root / key for key in REQUIRED), *icons]:
        if not path.resolve().is_relative_to(root) or path.stat().st_size > 12_000_000:
            raise ValueError("Invalid reference path or file size.")
        data = path.read_bytes()
        with Image.open(BytesIO(data), formats=["PNG"]) as im:
            if im.width * im.height > 32_000_000:
                raise ValueError("Reference dimensions too large.")
            im.verify()
        assets[path.relative_to(root).as_posix()] = data
    return assets


def install(db, storage, email, assets):
    owner = db._request(
        "POST", "rpc/content_admin_id", json_body={"admin_email": email}
    )
    if not owner:
        raise ValueError("No active admin for that email.")
    rows = db._request("GET", "workspaces", params={"slug": f"eq.{SLUG}"})
    if rows:
        ws = rows[0]
        if ws["owner_id"] != owner or ws["name"] != NAME or ws["status"] != "active":
            raise ValueError("Workspace conflict. Check slug, owner, name and status.")
    else:
        ws = db._request(
            "POST",
            "workspaces",
            json_body={
                "name": NAME,
                "slug": SLUG,
                "owner_id": owner,
                "description": "Educational shorts",
            },
        )[0]
    key = ws["id"]
    where = {"workspace_id": f"eq.{key}"}
    profiles = db._request("GET", "content_profiles", params=where)
    paths = {}
    uploaded = set()
    for name, data in assets.items():
        path = f"{key}/assets/{sha256(data).hexdigest()}.png"
        paths[name] = path
        if path not in uploaded:
            storage.upload(path, data, bucket=BUCKET, content_type="image/png")
            uploaded.add(path)
    if profiles:
        db._request(
            "PATCH", "content_profiles", params=where, json_body={"assets": paths}
        )
    else:
        style = Style(
            brand=NAME,
            ink="#222B3B",
            tone="Calm, precise and technical",
            art="Clean technical diagrams with restrained navy accents",
        )
        db._request(
            "POST",
            "content_profiles",
            json_body={
                "workspace_id": key,
                "assets": paths,
                "style": style.model_dump(),
            },
        )
    return key


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--admin-email")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    assets = inventory(args.checkout)
    print(f"Validated {len(assets)} private PNGs.")
    if args.apply:
        if not args.admin_email:
            parser.error("--apply requires --admin-email")
        from app.worker.db import WorkerDatabase
        from app.worker.storage import WorkerStorage

        print(
            "Installed workspace",
            install(WorkerDatabase(), WorkerStorage(), args.admin_email, assets),
        )
    else:
        print("Dry run. No database or storage writes.")


if __name__ == "__main__":
    main()
