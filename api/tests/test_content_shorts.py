import io
import shutil
import wave
from uuid import uuid4

import pytest
from app.mathesys.content import Brief, Manifest, Review, Style, prepare
from app.mathesys.short_media import encode, poster
from PIL import Image
from pydantic import ValidationError
from scripts.import_sky_high import REQUIRED, install, inventory

SOURCE = "Water freezes into ice. Ice melts into water."
PLAN = Manifest(
    headline="Changes of state",
    points=[
        {
            "label": "Freeze",
            "detail": "Water becomes ice.",
            "evidence": "Water freezes into ice.",
        },
        {
            "label": "Melt",
            "detail": "Ice becomes water.",
            "evidence": "Ice melts into water.",
        },
    ],
    takeaway="Water can change state.",
)


def brief(**kwargs):
    return Brief.model_validate(
        dict(
            {
                "title": "Water",
                "phase": "I",
                "mode": "Solve",
                "layout": "Auto",
                "seconds": 30,
                "excerpt": SOURCE,
            },
            **kwargs,
        )
    )


def test_layout_is_independent_and_sources_are_exclusive():
    assert brief().layout == "Panels"
    assert brief(mode="Memorize", layout="Diagram").layout == "Diagram"
    assert brief(mode="Understand").layout == "Diagram"
    assert brief(mode="Memorize").layout == "Table"
    with pytest.raises(ValidationError):
        brief(wiki_id=uuid4())
    with pytest.raises(ValidationError):
        brief(excerpt=" ")
    with pytest.raises(ValidationError):
        Style(brand="Test", paper="url(https://example.org)")


def test_review_and_evidence():
    project = {
        "files": {},
        "config": {"excerpt": SOURCE},
        "manifest": None,
        "script": None,
    }
    for step in ("graphic", "script", "audio", "video", "save"):
        with pytest.raises(ValueError):
            prepare(
                project, Review(action=step, revision=0, script="Bypass", manifest=PLAN)
            )
    with pytest.raises(ValueError):
        PLAN.grounded("Unrelated excerpt")
    project.update(
        manifest=PLAN.model_dump(),
        script="Old script",
        files={"png": "a", "mp3": "b", "mp4": "c"},
    )
    change = prepare(project, Review(action="graphic", revision=1, manifest=PLAN))
    assert change["files"] == {} and change["script"] is None
    assert project["files"]["mp4"] == "c"
    assert prepare(project, Review(action="audio", revision=1, script="New")) == {
        "files": {"png": "a"},
        "script": "New",
    }


def test_private_import(tmp_path):
    root = tmp_path / "dashboard/pipelines/intellex/reference"
    for name in (*REQUIRED, "icons/test.png"):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (4, 4)).save(path)
    assets = inventory(tmp_path)
    assert len(assets) == 6

    class Fake:
        owner = "owner"

        def _request(self, method, table, **args):
            if table.startswith("rpc/"):
                return self.owner
            if table == "workspaces":
                return [
                    {
                        "id": "one",
                        "owner_id": "owner",
                        "slug": "sky-high-academy",
                        "status": "active",
                        "name": "Sky High Academy",
                    }
                ]
            if method == "GET":
                return [{"style": {"brand": "Custom"}}]
            assert method == "PATCH" and set(args["json_body"]) == {"assets"}

        def upload(self, path, data, **args):
            assert (
                path.startswith("one/assets/") and args["bucket"] == "foundry-content"
            )

    fake = Fake()
    assert install(fake, fake, "admin@example.org", assets) == "one"
    fake.owner = "other"
    with pytest.raises(ValueError):
        install(fake, fake, "admin@example.org", assets)
    (root / "logos/logo.png").write_bytes(b"bad")
    with pytest.raises(OSError):
        inventory(tmp_path)


@pytest.mark.skipif(
    not (shutil.which("chromium") and shutil.which("ffmpeg")),
    reason="Requires system Chromium and FFmpeg",
)
def test_render_and_encode():
    config = {"style": Style(brand="Escaped <b>brand</b>").model_dump()}
    for layout in ("Diagram", "Panels", "Table"):
        png = poster(
            {**config, "layout": layout},
            PLAN.model_dump(),
            executable=shutil.which("chromium"),
        )
        assert Image.open(io.BytesIO(png)).size == (1080, 1920)
    sound = io.BytesIO()
    with wave.open(sound, "wb") as f:
        f.setparams((1, 2, 16000, 0, "NONE", "none"))
        f.writeframes(bytes(32000))
    mp3 = encode(sound.getvalue())
    assert b"ftyp" in encode(mp3, png)[:24]


def test_scope_and_stale_job(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock

    from app.routers import content
    from app.worker import content_runner
    from fastapi import HTTPException

    ws = SimpleNamespace(id=str(uuid4()))
    db = AsyncMock()
    db.select_one.return_value = None
    wiki_id = uuid4()
    with pytest.raises(HTTPException) as missing:
        asyncio.run(content.create(ws, db, brief(excerpt=None, wiki_id=wiki_id)))
    assert missing.value.status_code == 404
    assert db.select_one.call_args.kwargs["filters"] == {
        "workspace_id": f"eq.{ws.id}",
        "id": f"eq.{wiki_id}",
        "phase": "eq.I",
    }
    db.insert.assert_not_called()
    db.select_one.return_value = {"job": None, "files": {}}
    db.update.return_value = []
    with pytest.raises(HTTPException) as stale:
        asyncio.run(
            content.advance(ws, db, uuid4(), Review(revision=5, action="manifest"))
        )
    assert stale.value.status_code == 409
    assert db.update.call_args.kwargs["filters"]["revision"] == "eq.5"
    worker = Mock()
    worker._request.return_value = []
    monkeypatch.setattr(content_runner, "WorkerDatabase", lambda: worker)
    content_runner.execute("one", "stale")
    worker._request.assert_called_once_with(
        "GET", "content_projects", params={"id": "eq.one", "job": "eq.stale"}
    )
