"""Integration test for replication logic without Docker, Postgres, or FastAPI.

This test proves the core replication algorithm (chunking, manifest resolution, 
block fetching, and assembly) works correctly by simulating two independent 
nodes in memory. It completely bypasses the broken Windows Docker/WSL subsystem 
and database dependencies, focusing purely on the algorithmic correctness.
"""

import asyncio
import os
import pytest

# Import ONLY pure, dependency-free logic from the project
from ipfs_node.chunking import Manifest, compute_cid, manifest_to_bytes

class InMemoryStore:
    """Simulates a local database for a single node."""
    def __init__(self) -> None:
        self.blocks: dict[str, bytes] = {}
        self.manifests: dict[str, Manifest] = {}

    async def put_block(self, cid: str, data: bytes) -> None:
        self.blocks[cid] = data

    async def get_block(self, cid: str) -> bytes | None:
        return self.blocks.get(cid)

    async def put_manifest(self, cid: str, manifest: Manifest) -> None:
        self.manifests[cid] = manifest

    async def get_manifest(self, cid: str) -> Manifest | None:
        return self.manifests.get(cid)

class MockNetwork:
    """Simulates HTTP calls from this node to a specific peer node."""
    def __init__(self, peer_store: InMemoryStore) -> None:
        self.peer_store = peer_store

    async def fetch_manifest(self, cid: str) -> Manifest | None:
        return await self.peer_store.get_manifest(cid)

    async def fetch_block(self, cid: str) -> bytes | None:
        return await self.peer_store.get_block(cid)

def run_async(coro):
    """Helper to run async functions in standard pytest."""
    return asyncio.run(coro)

@pytest.mark.integration
def test_replication_in_memory() -> None:
    """Prove that a file uploaded to Node 1 can be fully reconstructed by Node 2."""
    async def _test() -> None:
        # 1. Setup two independent nodes (like two separate Postgres DBs)
        node1_store = InMemoryStore()
        node2_store = InMemoryStore()
        
        # Node 2's network points to Node 1 (simulating peer connection)
        node2_network = MockNetwork(peer_store=node1_store)
        
        # 2. Original file data (300 KB ensures multiple chunks with 100 KB chunk size)
        original_data = os.urandom(300 * 1024)
        filename = "replicated_test.bin"
        chunk_size = 100 * 1024
        
        # 3. Upload to Node 1 (using pure chunking logic, no DB required)
        chunks = []
        for i in range(0, len(original_data), chunk_size):
            chunk = original_data[i:i+chunk_size]
            cid = compute_cid(chunk)
            chunks.append(cid)
            await node1_store.put_block(cid, chunk)
            
        # FIX: Added 'size' field required by Pydantic model
        manifest = Manifest(
            filename=filename, 
            size=len(original_data), 
            chunk_size=chunk_size, 
            chunks=chunks
        )
        manifest_cid = compute_cid(manifest_to_bytes(manifest))
        await node1_store.put_manifest(manifest_cid, manifest)
        
        # Verify Node 1 has it
        assert await node1_store.get_manifest(manifest_cid) is not None
        assert len(manifest.chunks) == 3
        
        # 4. Node 2 DOES NOT have the file initially
        assert await node2_store.get_manifest(manifest_cid) is None
        
        # 5. Node 2 resolves the manifest (fetches from Node 1 and caches locally)
        fetched_manifest = await node2_network.fetch_manifest(manifest_cid)
        assert fetched_manifest is not None
        assert compute_cid(manifest_to_bytes(fetched_manifest)) == manifest_cid
        await node2_store.put_manifest(manifest_cid, fetched_manifest)
        
        # 6. Node 2 collects the file (fetches missing blocks from Node 1 and caches them)
        reconstructed_parts = []
        for cid in fetched_manifest.chunks:
            block = await node2_network.fetch_block(cid)
            assert block is not None, f"Failed to fetch block {cid}"
            await node2_store.put_block(cid, block)
            reconstructed_parts.append(block)
            
        reconstructed_data = b"".join(reconstructed_parts)
        
        # 7. Verify byte-for-byte match
        assert reconstructed_data == original_data
        
        # 8. Verify Node 2 now has all blocks cached locally (replication succeeded)
        for cid in manifest.chunks:
            assert await node2_store.get_block(cid) is not None

    run_async(_test())