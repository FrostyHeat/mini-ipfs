# mini-ipfs

A simplified IPFS storage. Nodes store files as content-addressed chunks
in Postgres and replicate them over plain HTTP. An uploader service generates
PNG images and pushes them to a node.

## How it works

- Upload: the file is cut into 256 KiB chunks; each chunk's CID is its hex SHA-256.
- Manifest: JSON `{filename, size, chunk_size, chunks[]}`. Its CID is the SHA-256
  of the canonical JSON (sorted keys), so it is identical on every node.
- Download: manifest -> chunks (local first, peer on a miss) -> assembly with a
  per-chunk hash check.
- Replication: after an upload the node pushes the file to its peers in the
  background (`PUT /files?replicate=false`). Missing blocks and manifests are
  also pulled on demand and cached locally.
- Discovery: `IPFS_PEER` is a seed address. Nodes announce themselves to it,
  merge the peer lists from replies, and gossip new addresses further, so a
  joining node becomes visible to the whole network without reconfiguration.

Real IPFS uses libp2p and multihash CIDs; here it is plain HTTP and hex SHA-256.

## Services

| Service  | URL                   | Swagger                        |
|----------|-----------------------|--------------------------------|
| node1    | http://localhost:8001 | http://localhost:8001/docs     |
| node2    | http://localhost:8002 | http://localhost:8002/docs     |
| uploader | http://localhost:8003 | http://localhost:8003/docs     |
| node3 (optional) | http://localhost:8004 | http://localhost:8004/docs |

## Run

Requires Docker with the Compose v2 plugin (`docker compose`).

```bash
docker compose up -d --build
```

Upload a file and download it from the other node:

```bash
curl -X PUT -F "file=@some.png" http://localhost:8001/files
# {"cid":"...","size":...,"chunks":...}
curl -o out.png http://localhost:8002/files/<cid>
```

Generate an image and upload it (the uploader does both):

```bash
curl -X POST "http://localhost:8003/images?width=800&height=600"
curl -o art.png http://localhost:8003/images/<cid>
```

Data lives in the `db1-data` / `db2-data` volumes and survives container
restarts (`docker compose down` keeps them; `down -v` wipes them).

### Third node (discovery demo)

```bash
docker compose -f docker-compose.yml -f docker-compose.third-node.yml up -d --build
curl http://localhost:8002/peers   # node3 appears without touching node2's config
```

## Tests

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

pytest                  # unit: chunking, CID, assembly, image generator
pytest -m integration   # replication scenario, one command
```

The integration test brings the stack up (`docker compose up -d --build`),
uploads a random file to node1, waits for replication, stops node1 via
`docker compose stop`, downloads the file from node2, compares the bytes and
starts node1 again. Ports 8001/8002 must be free.

## Configuration

Node (`ipfs-node`):

| Env               | Meaning                                  |
|-------------------|------------------------------------------|
| IPFS_DATABASE_URL | Postgres DSN                             |
| IPFS_SELF_URL     | How peers reach this node                |
| IPFS_PEER         | Seed peer address, optional              |
| IPFS_CHUNK_SIZE   | Chunk size in bytes, default 262144      |

Uploader: `IPFS_NODE_URL` (default `http://node1:8000`).

## Layout

```
node/ipfs_node/
  main.py       app + lifespan (DB pool, peer announcer)
  routes.py     HTTP endpoints
  service.py    upload / resolve / assemble logic
  storage.py    Postgres blocks + manifests
  peers.py      peer registry, push/pull, gossip
  chunking.py   chunks, CIDs, manifests (pure functions)
  config.py     env settings
uploader/uploader/
  main.py       generate-and-upload API
  drawing.py    PNG generator
tests/          unit tests + integration scenario
```

## Limitations

Uploads are read fully into memory; there is no auth, and CIDs are plain
hex SHA-256 rather than CIDv1. Fine for a demo, not for production.
