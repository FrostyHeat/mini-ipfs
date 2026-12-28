"""Peer registry and node-to-node HTTP calls."""

import asyncio
import logging

import httpx

from .chunking import Manifest

log = logging.getLogger(__name__)


class PeerNetwork:
    """Keeps track of other nodes and talks to them over HTTP."""

    def __init__(self, self_url: str, client: httpx.AsyncClient, seed: str | None = None) -> None:
        """Set up the registry.

        Args:
            self_url: Address of this node; never added to the registry.
            client: Shared HTTP client with a configured timeout.
            seed: Optional peer address taken from IPFS_PEER.
        """
        self.self_url = self_url
        self.client = client
        self._peers: set[str] = set()
        if seed:
            self.add(seed)

    def add(self, url: str) -> bool:
        """Register a peer address.

        Args:
            url: Base URL of the peer, e.g. http://node2:8000.

        Returns:
            True if the peer was new, False if already known or equal to self.
        """
        url = url.rstrip("/")
        if url == self.self_url or url in self._peers:
            return False
        self._peers.add(url)
        log.info("peer added: %s", url)
        return True

    def urls(self) -> list[str]:
        """List known peers.

        Returns:
            Sorted peer URLs, without this node itself.
        """
        return sorted(self._peers)

    async def announce_once(self) -> None:
        """Tell every known peer about this node and merge their replies.

        Returns:
            None.
        """
        for peer in self.urls():
            try:
                resp = await self.client.post(f"{peer}/peers", json={"url": self.self_url})
                resp.raise_for_status()
                known = resp.json().get("peers", [])
            except (httpx.HTTPError, ValueError):
                continue
            for url in known:
                self.add(url)

    async def announce_forever(self, interval: float = 10.0) -> None:
        """Re-announce periodically so peer lists heal after restarts.

        Args:
            interval: Seconds between announcement rounds.

        Returns:
            None. Runs until cancelled.
        """
        while True:
            await self.announce_once()
            await asyncio.sleep(interval)

    async def spread(self, url: str) -> None:
        """Gossip a newly seen peer to the rest of the network.

        Receivers gossip only about addresses they have not seen before,
        so the flood stops on its own.

        Args:
            url: Address of the node that just joined.

        Returns:
            None.
        """
        for peer in self.urls():
            if peer == url.rstrip("/"):
                continue
            try:
                await self.client.post(f"{peer}/peers", json={"url": url})
            except httpx.HTTPError:
                continue

    async def push_file(self, data: bytes, filename: str) -> None:
        """Replicate a freshly uploaded file to all peers.

        Args:
            data: Full file content.
            filename: Original file name.

        Returns:
            None. Failures are logged; the upload itself still succeeds.
        """
        for peer in self.urls():
            try:
                resp = await self.client.put(
                    f"{peer}/files",
                    params={"replicate": "false"},  # do not let the peer push it back
                    files={"file": (filename, data)},
                )
                resp.raise_for_status()
            except httpx.HTTPError as exc:
                log.warning("push to %s failed: %s", peer, exc)

    async def fetch_block(self, cid: str) -> bytes | None:
        """Try to download a block from any peer.

        Args:
            cid: Block content identifier.

        Returns:
            Bytes from the first peer that has it, else None.
        """
        resp = await self._first_hit(f"/blocks/{cid}")
        return resp.content if resp is not None else None

    async def fetch_manifest(self, cid: str) -> Manifest | None:
        """Try to download a manifest from any peer.

        Args:
            cid: Manifest content identifier.

        Returns:
            The manifest, or None if no peer has a valid copy.
        """
        # local=true stops the lookup from bouncing between peers forever.
        resp = await self._first_hit(f"/manifests/{cid}", params={"local": "true"})
        if resp is None:
            return None
        try:
            return Manifest.model_validate(resp.json())
        except ValueError:
            return None

    async def _first_hit(self, path: str, params: dict[str, str] | None = None) -> httpx.Response | None:
        """GET a path on each peer until one answers 200.

        Args:
            path: URL path starting with a slash.
            params: Optional query parameters.

        Returns:
            The first successful response, or None.
        """
        for peer in self.urls():
            try:
                resp = await self.client.get(f"{peer}{path}", params=params)
            except httpx.HTTPError:
                continue
            if resp.status_code == 200:
                return resp
        return None
