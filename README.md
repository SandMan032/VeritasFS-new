# VeritasFS — Demo repository

A concise, well-structured guide for running and exploring the VeritasFS demo: a chunked file distribution system that uses Merkle trees for verification and a smart-contract registry for metadata. This README now has a clear index, diagrams, and a navigable structure so you or your teammates can quickly find what you need.

--

Table of Contents
1. [Quick start (single-machine)](#quick-start-single-machine)
2. [Architecture diagrams](#architecture-diagrams)
3. [Repository layout](#repository-layout)
4. [Scripts reference (by role)](#scripts-reference-by-role)
5. [How it works (internals)](#how-it-works-internals)
6. [Multi-laptop & ngrok quickstart](#multi-laptop--ngrok-quickstart)
7. [Troubleshooting & FAQ](#troubleshooting--faq)
8. [Cleanup](#cleanup)
9. [Audit logs & formats](#audit-logs--formats)
10. [Next steps & suggested improvements](#next-steps--suggested-improvements)

## Quick start (single-machine)

If you just want to run the demo locally and see the full flow (prepare chunks → seed → leecher verify → reseed):

1. Install node & python deps

```powershell
cd M:\demo
npm install
py -3 -m pip install --user web3==6.0.0 flask requests colorama==0.4.6
```

2. Compile contracts and start Hardhat node

```powershell
npx hardhat compile
npx hardhat node
# copy a private key from the output to $env:DEPLOYER_PRIVATE_KEY
```

3. Deploy

```powershell
$env:DEPLOYER_PRIVATE_KEY = '0x<your_key_here>'
python .\scripts\deploy_contract.py
```

4. Prepare chunks

```powershell
.\scripts\prepare_and_verify.ps1 -File "input/sample.pdf" -ChunkSize 256 -OutDir "data/chunks"
```

5. Start an honest seeder (port 5000) and optionally a corrupted seeder (5001)

```powershell
python .\scripts\seeder.py --port 5000 --chunks_dir data/chunks
python .\scripts\seeder.py --port 5001 --chunks_dir data/chunks --corrupted
```

6. Run leecher and become a reseeder

```powershell
python .\scripts\leecher.py --seeders http://127.0.0.1:5000 http://127.0.0.1:5001 --file_path input/sample.pdf --output output/recovered_sample.pdf --become-seeder --reseed-port 6000 --reseed-dir data/recovered_chunks
```

7. Verify the reseeder

```powershell
Invoke-WebRequest http://127.0.0.1:6000/chunk/0 -OutFile .\tmp_chunk0
Get-Item .\tmp_chunk0 | Select Name,Length
```

## Architecture diagrams

Below are two diagrams: a high-level architecture and a chunk request/verification sequence. They are provided as Mermaid so supported renderers (GitHub, some markdown editors) will show them nicely.

### High-level architecture

```mermaid
flowchart LR
  A[Input file] --> B[Chunker (256B)]
  B --> C{Chunk files}
  C --> D[Seeder(s) (HTTP /chunk/<n>)]
  C --> E[Compute hashes -> Merkle root]
  E --> F[Smart contract registry]
  D --> G[Leecher(s)]
  F --> G
  G --> H[Verification + reconstruct]
  H --> I[Reseeder (optional)]
```

### Sequence: request, verify, reseed

```mermaid
sequenceDiagram
  participant L as Leecher
  participant S as Seeder
  participant C as Contract

  L->>S: GET /chunk/0
  S-->>L: chunk bytes
  L->>L: compute leaf=sha256(chunk)
  L->>C: fetch root_hash (or read local metadata)
  L->>L: verify_proof(leaf, proof, root)
  alt verified
    L->>L: append chunk
  else corrupted
    L->>S: mark failure, try next seeder
  end
  Note over L: After full success -> optionally start local reseeder
```

If Mermaid rendering isn't available where you view this README, the diagrams are also captured as ASCII descriptions in the [How it works](#how-it-works-internals) section.

## Repository layout

- `contracts/` — Solidity contract(s). Key file: `FileRegistry.sol`.
- `scripts/` — Python utilities and demos (seeder, leecher, chunker, helpers).
- `input/` — Example files (e.g. `input/sample.pdf`).
- `data/chunks/` — Generated chunk files: `chunk_0`, `chunk_1`, ...
- `data/recovered_chunks/` — leecher-created reseedable chunks.
- `output/` — Reconstructed files written by leechers.
- `logs/` — `demo.log`, `leecher_audit.json` and other artifacts.

See the [Scripts reference (by role)](#scripts-reference-by-role) for per-script details.

## Scripts reference (by role)

This section groups scripts by what role they play in the demo.

### Chunking / hashing / helpers

- `scripts/file_processor.py` — CHUNK_SIZE=256, `chunk_file`, `save_chunks`.
- `scripts/prepare_chunks.py` — CLI wrapper for `file_processor`.
- `scripts/compute_hashes.py` — compute file SHA256, Merkle root, chunk_count.
- `scripts/prepare_and_verify.ps1` — PowerShell helper (sanitizes pasted paths).

### Seeder

- `scripts/seeder.py` — Flask HTTP server exposing `/chunk/<index>`; flags `--port`, `--host`, `--chunks_dir`, `--corrupted`.

### Leecher

- `scripts/leecher.py` — downloads and verifies chunks using Merkle proofs. Flags: `--seeders`, `--file_path`, `--output`, `--become-seeder`, `--reseed-port`, `--reseed-dir`.
- Behavior: per-chunk boxed logs, per-seeder consecutive failure tracking and blacklisting (threshold 3), writes `logs/leecher_audit.json`.

### Chain interactions

- `scripts/deploy_contract.py` — deploys `FileRegistry` using `DEPLOYER_PRIVATE_KEY` env var.
- `scripts/register_file.py` — registers file metadata (file_hash, root_hash, chunk_count) with the deployed contract.

## Explaining code — exhaustive file & function reference

This section documents the repository files (especially those in `scripts/`) and the important functions and methods they provide. It is written to help you understand, modify, and extend the project safely.

General conventions used across the codebase:
- CLI scripts accept `--chunk-size` where relevant; keep this consistent across chunk generation, hash computation, and leecher verification.
- Hashes are expressed as raw bytes internally and hex strings with `0x` prefix in CLI output and on-chain interactions.
- The Merkle tree layers and proofs are built using sha256(left + right) on 32-byte digests; odd nodes are duplicated.

Files and responsibilities (by path)

- `scripts/file_processor.py`
  - Purpose: core chunking utilities.
  - Public API (functions commonly used by other scripts):
    - `chunk_file(file_path: str) -> List[bytes]`
      - Reads `file_path` in binary, yields sequential blocks sized by `CHUNK_SIZE` except possibly the last block.
      - Returns an ordered list of byte-strings. Callers rely on list order to match chunk indices used by seeders/leecher.
      - Edge cases: empty files -> returns `[]`; very large files -> returns many items (consider streaming for memory-limited environments).

    - `save_chunks(chunks: List[bytes], outdir: str) -> None`
      - Atomically writes chunk files to `outdir` as `chunk_0`, `chunk_1`, ...
      - Implementation note: current write path may simply overwrite files; for production demos consider writing to a temp file then rename.

- `scripts/prepare_chunks.py`
  - Purpose: CLI wrapper to call into `file_processor` with optional `--chunk-size` override.
  - Behavior: accepts `--file`, `--chunk-size`, `--outdir`; prints a summary of number of chunks written.

- `scripts/compute_hashes.py`
  - Purpose: compute canonical `file_hash` (sha256 of whole file), per-chunk leaf hashes, and the Merkle root/hash.
  - Public behavior: prints `file_hash`, `root_hash`, and `chunk_count` and optionally writes a small JSON metadata file (if implemented).
  - Important: callers use `file_hash` and `root_hash` when registering the file on-chain.

- `scripts/merkel_tree.py`
  - Purpose: the cryptographic primitives for building and verifying Merkle trees.
  - Functions:
    - `sha256(data: bytes) -> bytes` — returns 32-byte digest.
    - `build_merkle_tree(leaves: List[bytes]) -> Tuple[bytes, List[List[bytes]]]` — returns `(root, tree)` where `tree[0]` are the leaf digests and later layers are parent layers.
    - `get_proof(tree: List[List[bytes]], index: int) -> List[bytes]` — extracts sibling nodes needed to verify a leaf at `index`.
    - `verify_proof(leaf: bytes, proof: List[bytes], root: bytes, index: int) -> bool` — recomputes upward and returns equality with `root`.
  - Edge behaviours: when `leaves` is empty the function should raise; identical leaves are handled naturally.

- `scripts/logger.py`
  - Purpose: unified logger configuration: colorized console (ANSI) + UTF-8 file logs.
  - Features:
    - Wraps stdout/stderr to avoid Windows `UnicodeEncodeError` by replacing unencodable characters.
    - Provides convenience loggers for modules to use (`logger = configure_logger(__name__)` style).

- `scripts/seeder.py`
  - Purpose: serve chunk bytes over HTTP (Flask).
  - Key behavior and functions:
    - On startup: loads `--chunks_dir`, builds an index of available chunk files (numerical sort of `chunk_N` filenames), and logs the chunk count.
    - Endpoint: `GET /chunk/<int:index>` -> returns raw bytes with `200` or `404`.
    - `--corrupted` mode mutates some returned bytes to demo verification failures. This is strictly for demos.
  - Caveat: seeders load chunk listings at start; if you regenerate `data/chunks` you must restart the seeder to pick up the new files.

- `scripts/leecher.py`
  - Purpose: orchestrate downloading and verifying chunks from seeders, reconstruct file, and optionally reseed.
  - Main responsibilities:
    - Load file metadata (root hash, chunk_count) either from `compute_hashes.py` output, CLI args, or by computing from a provided `--file_path`.
    - For each chunk index `i`:
      - Iterate configured `--seeders` in order, perform HTTP GET `/chunk/i`.
      - If response arrives: compute `leaf = sha256(bytes)`, call `verify_proof(leaf, proof, root, i)`.
      - On verification success: accept chunk and write to temporary recovered storage.
      - On failure: increase per-seeder consecutive failure counter; after N failures (3) mark seeder as blacklisted and skip it for the remainder of the run.
    - After all chunks are verified: write the reconstructed file to `--output` and optionally run a reseeder process when `--become-seeder` is provided.
  - Audit & logging:
    - Writes `logs/leecher_audit.json` with `chunk_attempts`, `chunk_success_from`, `verification_attempts`, `verification_failures`, per-seeder stats, and final summary.
    - `LEECHER_DEBUG=1` can be used to get short hex prefixes of returned data for debugging.
  - Edge cases & recovery:
    - If a chunk is unavailable from all seeders, the run fails early with a message indicating which index and which seeders were tried.
    - Network timeouts, 5xx errors, and partial responses are handled with retries and per-seeder failure counting.

- `scripts/deploy_contract.py`
  - Purpose: deploy `FileRegistry.sol` onto a local Hardhat network.
  - Behavior:
    - Reads `DEPLOYER_PRIVATE_KEY` from environment, trims whitespace, and uses web3.py to submit a contract deployment transaction.
    - Waits for the transaction receipt and writes `deployed_address.txt` with the contract address.
  - Edge cases: missing or malformed private key -> script refuses to run; out-of-gas or network connection failures -> prints helpful error message.

- `scripts/register_file.py`
  - Purpose: register file metadata on the deployed registry contract.
  - Behavior:
    - Validates `--file_hash` and `--root_hash` hex formats and `--chunk_count` as integer, then calls the contract with the deployer account.

- `scripts/blockchain_utils.py`
  - Purpose: helper wrappers for web3 interactions (connect provider, load ABI, format bytes/hex).
  - Common helpers: `connect_provider(rpc_url)`, `load_contract(abi_path, address, web3)`, and hex/bytes conversions.

- `scripts/demo.py`, `scripts/tmp_*.py`, `debug_*.py`
  - Purpose: development and debugging harnesses. Useful for reproducing steps in small scripts; not required for the main demo flow.

- PowerShell helpers and docs
  - `scripts/prepare_and_verify.ps1` — sanitizes pasted paths, sets chunk-size, and calls `prepare_chunks.py`.
  - `runbook.txt`, `runbook.json`, `multiple.json` — step-by-step run instructions and multi-laptop quickstarts.

- Contract `contracts/FileRegistry.sol`
  - Purpose: store `file_hash`, `root_hash`, and `chunk_count` with an owner and emit events on registration.
  - Typical methods (conceptual):
    - `registerFile(bytes32 fileHash, bytes32 rootHash, uint256 chunkCount)`
    - `getFile(bytes32 fileHash) -> (owner, rootHash, chunkCount, registeredAt)`

If you'd like, I can now open each script and add or improve inline docstrings and type annotations. I can also generate a markdown API reference from the actual function signatures if you want exact signatures rather than descriptive summaries.

### Detailed function reference (exact functions & signatures)

Below are the main Python modules and the functions/classes they expose (actual signatures taken from the repository). Use these as a quick API reference.

- `scripts/file_processor.py`
  - `CHUNK_SIZE: int` — default 256
  - `chunk_file(file_path: str='input/demo_file.txt') -> List[bytes]`
  - `save_chunks(chunks: List[bytes], directory: str='data/chunks') -> None`

- `scripts/merkel_tree.py`
  - `sha256(data: bytes) -> bytes`
  - `build_merkle_tree(chunks: List[bytes]) -> Tuple[bytes, List[List[bytes]]]`
  - `get_proof(tree: List[List[bytes]], index: int) -> List[bytes]`
  - `verify_proof(leaf: bytes, proof: List[bytes], root: bytes, index: int) -> bool`

- `scripts/prepare_chunks.py` (CLI)
  - CLI args: `--file`, `--chunk-size`, `--outdir`
  - Dynamically sets `file_processor.CHUNK_SIZE`, calls `chunk_file` and `save_chunks`.

- `scripts/compute_hashes.py`
  - `compute(file_path: str='input/demo_file.txt', chunk_size: int = CHUNK_SIZE) -> None`
  - CLI wrapper: accepts `--file` and `--chunk-size` then calls `compute(...)`.

- `scripts/seeder.py`
  - `load_chunks(chunks_dir: str) -> None` — loads and caches chunk bytes
  - Flask endpoint: `serve_chunk(index: int)` mapped to `GET /chunk/<index>`
  - CLI args: `--host`, `--port`, `--chunks_dir`, `--corrupted`

- `scripts/leecher.py`
  - `class Leecher(seedlers: List[str], chunk_count: int, root_hash: bytes, proofs: List[List[bytes]])`
    - Methods:
      - `download_chunk_from_seeder(seeder_url: str, index: int) -> Optional[bytes]`
      - `verify_chunk(chunk_data: bytes, index: int) -> bool`
      - `download_file() -> bytes`
  - Helper: `_ascii_chunk_box(index: int, lines: list) -> str`
  - Utility: `write_chunks_to_dir(chunks: List[bytes], directory: str='data/recovered_chunks') -> None`
  - CLI: `--seeders`, `--file_path`, `--output`, `--become-seeder`, `--reseed-port`, `--reseed-dir`

- `scripts/logger.py`
  - `ColoredFormatter(logging.Formatter)` class — applies ANSI colors to console output
  - `get_logger(name: str = __name__, logfile: str = 'logs/demo.log', level: int = logging.INFO) -> logging.Logger`

- `scripts/deploy_contract.py`
  - `deploy_contract(w3, contract_interface, private_key) -> str` — deploys contract and returns address
  - CLI: reads `artifacts/.../FileRegistry.json` and uses `DEPLOYER_PRIVATE_KEY` from env

- `scripts/register_file.py`
  - `load_deployed_address() -> Optional[str]`
  - `main()` - CLI entrypoint that validates args and calls the contract `registerFile` function

- `scripts/blockchain_utils.py`
  - `class BlockchainUtils(web3_provider_url: str, contract_address: str, abi_path: str)`
    - `register_file(private_key, file_hash, root_hash, chunk_count) -> receipt`
    - `get_file_metadata(file_hash) -> dict`

If you'd like, I can also generate a markdown file `docs/api.md` containing these signatures plus short examples showing how to call each function programmatically (for example, how to call `deploy_contract` from a Python test). Do you want me to create that file next?

## How it works (internals)

- Chunking: sequential reads into CHUNK_SIZE (256 bytes). Last chunk may be shorter.
- Leaf hash: leaf = sha256(chunk_bytes).
- Merkle parent: parent = sha256(left_bytes + right_bytes) where left/right are raw 32-byte digests.
- Odd node handling: last node duplicates itself when pairing.
- Proof: the sibling list from leaf to root; verification recomputes up to root.

ASCII summary of the verification flow:

1. leecher requests chunk N from seeder S.
2. leecher computes leaf = sha256(chunk_bytes).
3. using `get_proof(tree, N)` it assembles the proof (or reads proof from metadata).
4. verify_proof(leaf, proof, root) must be true for the chunk to be accepted.

Security note: leecher will discard any chunk that fails verification; after a few per-seeder failures the seeder is blacklisted.

## Multi-laptop & ngrok quickstart

1. On source laptop: prepare chunks and start seeder bound to 0.0.0.0

```powershell
.\scripts\prepare_and_verify.ps1 -File "input/sample.pdf" -ChunkSize 256 -OutDir "data/chunks"
python .\scripts\seeder.py --host 0.0.0.0 --port 5000 --chunks_dir data/chunks
```

2. Add a temporary firewall rule (Admin PowerShell)

```powershell
New-NetFirewallRule -DisplayName "VeritasFS Seeder" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 5000
```

3. On remote laptop: run leecher with source IP

```powershell
python .\scripts\leecher.py --seeders http://<source-ip>:5000 --file_path input/sample.pdf --output output/recovered_from_source.pdf --become-seeder --reseed-port 6000
```

If hosts are on different networks, run `ngrok http 5000` on the source and pass the public `https://` URL to leechers.

## Troubleshooting & FAQ

- Unicode/box characters on Windows: ensure `colorama` is installed. If you still see errors, run PowerShell with UTF-8 or set `LEECHER_DEBUG=1` to get ASCII-friendly logs.
- Seeder stale bytes: restart the seeder after regenerating `data/chunks`.
- Verification fails: check `compute_hashes.py` output (file_hash/root_hash/chunk_count) and confirm leecher used the same `--file_path` and `--chunk-size`.
- Identifying bad seeder: set `LEECHER_DEBUG=1` to print short hex prefixes of bad chunks and see which seeder returned differing bytes.

## Cleanup

Preview deletes with `-WhatIf` first:

```powershell
Remove-Item .\data\chunks -Recurse -Force -WhatIf
Remove-Item .\data\recovered_chunks -Recurse -Force -WhatIf
Remove-Item .\output -Recurse -Force -WhatIf
Remove-Item .\logs -Recurse -Force -WhatIf
Remove-Item .\deployed_address.txt -Force -WhatIf
```

Then run without `-WhatIf` to actually remove.

To clear hardhat artifacts:

```powershell
npx hardhat clean
```

## Audit logs & formats

- `logs/demo.log` — text logs (console + file handler, UTF-8 file).
- `logs/leecher_audit.json` — per-chunk audit with `chunk_attempts`, `chunk_success_from`, `verification_attempts`, `verification_failures`, `total_requests`, and `summary`.

## Next steps & suggested improvements

- Persist blacklist state into `logs/leecher_audit.json` (helpful for post-mortem).
- Add `--blacklist-threshold` to `scripts/leecher.py` to make the threshold configurable.
- Add a `--watch` mode to `scripts/seeder.py` for demo convenience (auto-reload chunks on disk changes).

## Blockchain integration (Hardhat, Solidity, deployment)

This project uses Hardhat for contract compilation and a small Solidity registry contract (`FileRegistry.sol`) to store the Merkle root commitment and chunk count. The Python scripts use `web3.py` to deploy and interact with the contract. Below are the exact pieces used and how they tie together.

### Hardhat configuration (`hardhat.config.js`)

Key points from the repo file:

```javascript
module.exports = {
  solidity: { compilers: [ { version: "0.8.9" } ] },
  networks: { localhost: { url: "http://127.0.0.1:8545" } }
}
```

- Solidity compiler: 0.8.9 (set under `solidity.compilers`). This ensures the contract is compiled with the same feature set and overflow rules expected by the Python/web3 tools.
- Network: `localhost` is configured to `http://127.0.0.1:8545`. When you run `npx hardhat node`, Hardhat starts a JSON-RPC endpoint on `8545` that `deploy_contract.py` and `register_file.py` use.

Common commands:

```powershell
# Compile contracts
npx hardhat compile

# Start a local node (runs on 8545)
npx hardhat node
```

When the node starts it prints pre-funded accounts and their private keys — copy one into `DEPLOYER_PRIVATE_KEY` in your PowerShell session before running `deploy_contract.py`.

### Solidity contract: `contracts/FileRegistry.sol`

This is a minimal registry contract. Key elements:

- Data model:
  - `struct File { bytes32 rootHash; uint256 chunkCount; address owner; }`
  - `mapping(bytes32 => File) public files;` — maps `fileHash` (sha256 of the whole file) to the File struct.

- Events:
  - `event FileRegistered(bytes32 indexed fileHash, address indexed owner);` — emitted after a successful registration.

- Functions:
  - `function registerFile(bytes32 fileHash, bytes32 rootHash, uint256 chunkCount) external`:
    - Registers a file if it hasn't been registered already.
    - Guards: `require(files[fileHash].owner == address(0), "File already registered");` prevents overwriting an existing registration.
    - Stores the `rootHash`, `chunkCount`, and `msg.sender` as owner, then emits `FileRegistered`.
  - `function getFile(bytes32 fileHash) external view returns (bytes32 rootHash, uint256 chunkCount, address owner)`:
    - Returns stored metadata for off-chain clients.

Design notes:
- The contract stores only the metadata (root & chunk count). The actual file bytes remain off-chain and are retrieved from seeders.
- Using `fileHash` (sha256 of full file) as the map key allows clients to identify a file unambiguously; the Merkle `rootHash` encodes chunk integrity.

### Node / package.json

`package.json` includes Hardhat and related devDependencies and provides `npm run test` which runs `hardhat test`. Typical lifecycle commands are `npm install` then `npx hardhat compile`.

### Python integration (deploy & register)

- `scripts/deploy_contract.py`:
  - Uses `web3.py` to deploy the compiled artifact `artifacts/contracts/FileRegistry.sol/FileRegistry.json` to the Hardhat node running at `http://127.0.0.1:8545`.
  - Reads the deployer private key from `DEPLOYER_PRIVATE_KEY` (strip whitespace; ensure `0x` prefix). Validates the private key format (32 byte hex).
  - Writes the deployed contract address to `deployed_address.txt` for later use by `register_file.py`.

- `scripts/register_file.py`:
  - Loads the deployed address (tries repo-relative `deployed_address.txt` first), loads the contract ABI from the Hardhat artifact JSON, and calls `registerFile(file_hash, root_hash, chunk_count)`.
  - Validates `file_hash` and `root_hash` formats (must be `0x` followed by 64 hex chars) and `chunk_count` as an integer.

Example deployment flow (single-machine):

```powershell
npx hardhat node
# in the running node terminal, copy one private key
$env:DEPLOYER_PRIVATE_KEY = '0x0123...abcd'
python .\scripts\deploy_contract.py
python .\scripts\compute_hashes.py --file input/sample.pdf --chunk-size 256
# assume compute printed file_hash/root_hash/chunk_count
python .\scripts\register_file.py --file_hash 0x... --root_hash 0x... --chunk_count 324
```

### Reading metadata from chain

After registration, clients can call `getFile(fileHash)` using `web3.py` or any other web3 client. The `scripts/blockchain_utils.py` contains a small `BlockchainUtils` class that demonstrates how to instantiate a `Web3` provider, load the contract ABI, and call `getFile` or `register_file` from Python.

### Security and operational notes

- The registry is intentionally simple — it does not provide access control beyond the `owner` stored in the struct and it does not perform any content availability checks.
- Use a temporary or local deployer private key for the demo. Do not store real funds' keys in plaintext in demo environments.
- Gas/settings: the Python deploy/register scripts set conservative gas limits (e.g., 3000000 for deploy, 300000 for register). Hardhat local node has ample gas; on public networks tune gas appropriately.
