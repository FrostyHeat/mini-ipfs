"""Uploader service: generates an image and stores it on an ipfs-node."""

import os
import random
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from pydantic import BaseModel

from .drawing import render_image

NODE_URL = os.environ.get("IPFS_NODE_URL", "http://node1:8000").rstrip("/")


class UploadReport(BaseModel):
    """Result of a generate-and-upload call."""

    cid: str
    filename: str
    size: int
    chunks: int


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create the shared HTTP client for the node.

    Args:
        app: Application being started.

    Yields:
        Once, while the client stays open.
    """
    async with httpx.AsyncClient(base_url=NODE_URL, timeout=60.0) as client:
        app.state.client = client
        yield


app = FastAPI(
    title="uploader",
    description="Generates a PNG image and uploads it to the IPFS node.",
    version="1.0.0",
    lifespan=lifespan,
)


def get_client(request: Request) -> httpx.AsyncClient:
    """Take the node HTTP client from application state.

    Args:
        request: Incoming request.

    Returns:
        Client configured with the node base URL.
    """
    return request.app.state.client


ClientDep = Annotated[httpx.AsyncClient, Depends(get_client)]


@app.post("/images", tags=["uploader"], summary="Generate an image and upload it")
async def generate_and_upload(
    client: ClientDep,
    width: int = Query(512, ge=16, le=2048),
    height: int = Query(512, ge=16, le=2048),
    seed: int | None = Query(None, description="Fix the seed to reproduce the same image and CID."),
) -> UploadReport:
    """Generate a PNG locally and send it to the configured node.

    Args:
        client: HTTP client for the node.
        width: Image width in pixels.
        height: Image height in pixels.
        seed: Optional RNG seed; random when omitted.

    Returns:
        CID reported by the node plus file metadata.
    """
    if seed is None:
        seed = random.randrange(2**31)
    payload = render_image(width, height, seed)
    filename = f"art-{seed}-{width}x{height}.png"
    try:
        resp = await client.put("/files", files={"file": (filename, payload, "image/png")})
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=exc.response.status_code, detail=exc.response.text) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"node unavailable: {exc}") from exc
    body = resp.json()
    return UploadReport(cid=body["cid"], filename=filename, size=len(payload), chunks=body["chunks"])


@app.get("/images/{cid}", tags=["uploader"], summary="Fetch an uploaded image")
async def fetch_image(cid: str, client: ClientDep) -> Response:
    """Download a previously uploaded image through the node.

    Args:
        cid: Root CID returned by the upload.
        client: HTTP client for the node.

    Returns:
        PNG bytes.
    """
    try:
        resp = await client.get(f"/files/{cid}")
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=exc.response.status_code, detail=exc.response.text) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"node unavailable: {exc}") from exc
    return Response(content=resp.content, media_type="image/png")


@app.get("/health", tags=["health"], summary="Liveness probe")
async def health() -> dict[str, str]:
    """Report that the service is up.

    Returns:
        A fixed status dict.
    """
    return {"status": "ok"}
