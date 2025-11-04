import requests
from merkel_tree import sha256, verify_proof
from merkel_tree import get_proof, build_merkle_tree
import argparse
import sys
import subprocess
import os
import json
from typing import Optional
import logging
# Import logger robustly so the script works when executed directly or as a package
try:
    from logger import get_logger
except Exception:
    try:
        from .logger import get_logger
    except Exception:
        from scripts.logger import get_logger

# allow enabling DEBUG output by setting the env var LEECHER_DEBUG=1
log_level = logging.DEBUG if os.environ.get('LEECHER_DEBUG') in ('1', 'true', 'True') else logging.INFO
log = get_logger('leecher', level=log_level)

# Determine chunk size from the project's file_processor module so leecher
# computes the same Merkle tree chunking as the seeders and prepare scripts.
try:
    from scripts.file_processor import CHUNK_SIZE
except Exception:
    try:
        from file_processor import CHUNK_SIZE
    except Exception:
        CHUNK_SIZE = 256


class Leecher:
    def __init__(self, seeders, chunk_count, root_hash, proofs):
        self.seeders = seeders
        self.chunk_count = chunk_count
        self.root_hash = root_hash
        self.proofs = proofs
        self.downloaded_chunks = [None] * chunk_count
        # audit data
        self.audit = {
            'chunk_attempts': [ [] for _ in range(chunk_count) ],
            'chunk_success_from': [ None for _ in range(chunk_count) ],
            'verification_failures': 0,
            'corrupted_chunks': [],
            'verification_attempts': 0,
            'total_requests': 0
        }
        # per-seeder stats for detecting bad/consistently-failing seeders
        # structure: { seeder_url: {'consecutive_failures': int, 'blacklisted': bool} }
        self.seeder_stats = {s: {'consecutive_failures': 0, 'blacklisted': False} for s in self.seeders}
        # how many consecutive failures before we mark a seeder as blacklisted
        self.BLACKLIST_THRESHOLD = 3

    def download_chunk_from_seeder(self, seeder_url, index):
        try:
            url = f"{seeder_url}/chunk/{index}"
            r = requests.get(url, timeout=5)
            self.audit['total_requests'] += 1
            if r.status_code == 200:
                log.info(f"Got chunk {index} from {seeder_url}")
                self.audit['chunk_attempts'][index].append({'seeder': seeder_url, 'status': 200})
                return r.content
            else:
                log.warning(f"Seeder {seeder_url} failed with status {r.status_code}")
                self.audit['chunk_attempts'][index].append({'seeder': seeder_url, 'status': r.status_code})
        except Exception as e:
            log.warning(f"Error contacting {seeder_url}: {e}")
            self.audit['chunk_attempts'][index].append({'seeder': seeder_url, 'status': 'error', 'error': str(e)})
        return None

    def verify_chunk(self, chunk_data, index):
        leaf = sha256(chunk_data)
        proof = self.proofs[index]
        # count verification attempt
        self.audit['verification_attempts'] += 1
        return verify_proof(leaf, proof, self.root_hash, index)

    def download_file(self):
        for i in range(self.chunk_count):
            valid_chunk = None
            for seeder in self.seeders:
                # skip seeder if previously blacklisted
                stats = self.seeder_stats.get(seeder)
                if stats and stats.get('blacklisted'):
                    log.info(f"Skipping blacklisted seeder {seeder} for chunk {i}")
                    continue
                # Log a small ASCII box describing the step-by-step progress
                log.info(_ascii_chunk_box(i, [f"Requesting from {seeder}..."]))
                data = self.download_chunk_from_seeder(seeder, i)
                if data is None:
                    log.warning(_ascii_chunk_box(i, [f"No response from {seeder}. Trying next seeder..."]))
                    # increment failure counter for this seeder
                    try:
                        self.seeder_stats[seeder]['consecutive_failures'] += 1
                    except Exception:
                        pass
                    # blacklist if threshold reached
                    if self.seeder_stats.get(seeder, {}).get('consecutive_failures', 0) >= self.BLACKLIST_THRESHOLD:
                        self.seeder_stats[seeder]['blacklisted'] = True
                        log.warning(f"Seeder {seeder} marked blacklisted after {self.BLACKLIST_THRESHOLD} consecutive failures")
                    continue
                log.info(_ascii_chunk_box(i, [f"Received ({len(data)} bytes). Verifying..."]))
                verified = False
                try:
                    verified = self.verify_chunk(data, i)
                except Exception as e:
                    log.warning(_ascii_chunk_box(i, [f"Verification error: {e}"]))

                if verified:
                    valid_chunk = data
                    log.info(_ascii_chunk_box(i, [f"Result: VERIFIED (from {seeder})"]))
                    self.audit['chunk_success_from'][i] = seeder
                    # reset consecutive failure counter for this seeder on success
                    try:
                        self.seeder_stats[seeder]['consecutive_failures'] = 0
                    except Exception:
                        pass
                    break
                else:
                    # Detected corrupted/invalid data from this seeder for this chunk.
                    self.audit['verification_failures'] += 1
                    log.warning(_ascii_chunk_box(i, [f"Result: CORRUPTED or INVALID from {seeder}"]))

                    # Record corrupted chunk info (index + seeder + short hex prefix) for audit
                    try:
                        prefix = data[:16]
                        hexprefix = prefix.hex()
                    except Exception:
                        hexprefix = None
                    # ensure we don't duplicate entries for the same index/seeder
                    existing = any((c.get('index') == i and c.get('seeder') == seeder) for c in self.audit.get('corrupted_chunks', []))
                    if not existing:
                        self.audit.setdefault('corrupted_chunks', []).append({'index': i, 'seeder': seeder, 'prefix': hexprefix})

                    # If this is the first time we suspect this seeder of corruption,
                    # prompt the user whether they want to switch to a verified seeder
                    # instead of silently continuing. In non-interactive sessions
                    # (no TTY) default to switching.
                    try:
                        if not self.seeder_stats[seeder].get('suspected_corrupted'):
                            self.seeder_stats[seeder]['suspected_corrupted'] = True
                            prompt_msg = (f"Seeder {seeder} appears to serve corrupted data for chunk {i}.\n"
                                          "Files may be corrupted. Do you wish to switch to a verified seeder? [y/N]: ")
                            user_choice = 'y' if not sys.stdin.isatty() else input(prompt_msg)
                            if user_choice and user_choice.lower().startswith('y'):
                                # Mark seeder blacklisted and continue to next seeder
                                self.seeder_stats[seeder]['blacklisted'] = True
                                log.info(f"User chose to switch away from seeder {seeder}; marked blacklisted.")
                                # increment failure counter too
                                try:
                                    self.seeder_stats[seeder]['consecutive_failures'] += 1
                                except Exception:
                                    pass
                                continue
                            else:
                                # User chose not to continue - abort and discard any progress
                                log.warning("User opted to abort due to corrupted data. Discarding downloaded chunks and exiting.")
                                # Raise a specific exception to be handled by the caller/main
                                raise Exception("Aborted by user due to corrupted seeder data")
                        else:
                            # already suspected; increment counters and possibly blacklist
                            try:
                                self.seeder_stats[seeder]['consecutive_failures'] += 1
                            except Exception:
                                pass
                            if self.seeder_stats.get(seeder, {}).get('consecutive_failures', 0) >= self.BLACKLIST_THRESHOLD:
                                self.seeder_stats[seeder]['blacklisted'] = True
                                log.warning(f"Seeder {seeder} marked blacklisted after {self.BLACKLIST_THRESHOLD} consecutive verification failures")
                            # continue to next seeder
                            continue
                    except Exception:
                        # If anything goes wrong during the prompt handling, ensure we don't
                        # silently ignore and instead abort to be safe.
                        raise
            if valid_chunk is None:
                raise Exception(f"Failed to get valid chunk {i} from any seeder.")
            self.downloaded_chunks[i] = valid_chunk

        return b''.join(self.downloaded_chunks)


def _ascii_chunk_box(index: int, lines: list) -> str:
    """Return an ASCII box for chunk messages. Lines should be the inner content lines.

    Example:
    ┌─ Chunk 0 ─────────
    │ Requesting from http://...
    │ Received (1024 bytes). Verifying...
    │ Result: VERIFIED
    └──────────────────
    """
    # Prefer Unicode box-drawing characters, but fall back to simple ASCII
    # if the current stdout encoding can't represent them.
    # Check the stderr encoding (logger writes to stderr stream) to decide
    # whether box-drawing characters are safe to emit. Fall back to ASCII
    # if the encoding can't represent the characters.
    try:
        enc = (sys.stderr.encoding or 'utf-8')
        '┌'.encode(enc)
        use_unicode = True
    except Exception:
        use_unicode = False

    if use_unicode:
        header = f"┌─ Chunk {index} " + "─" * 20
        footer = "└" + "─" * (len(header) - 1)
        boxed = [header]
        for l in lines:
            boxed.append(f"│ {l}")
        boxed.append(footer)
        s = "\n".join(boxed)
        # Ensure returned string contains only characters representable
        # in the current stderr encoding to avoid UnicodeEncodeError in
        # the logging subsystem. Replace unencodable characters.
        try:
            enc = (sys.stderr.encoding or 'utf-8')
            s = s.encode(enc, errors='replace').decode(enc, errors='replace')
        except Exception:
            pass
        return s
    else:
        header = f"+- Chunk {index} " + "-" * 20
        footer = "+" + "-" * (len(header) - 1)
        boxed = [header]
        for l in lines:
            boxed.append(f"| {l}")
        boxed.append(footer)
        s = "\n".join(boxed)
        try:
            enc = (sys.stderr.encoding or 'utf-8')
            s = s.encode(enc, errors='replace').decode(enc, errors='replace')
        except Exception:
            pass
        return s

    def download_file(self):
        for i in range(self.chunk_count):
            valid_chunk = None
            for seeder in self.seeders:
                # Log a small ASCII box describing the step-by-step progress
                log.info(_ascii_chunk_box(i, [f"Requesting from {seeder}..."]))
                data = self.download_chunk_from_seeder(seeder, i)
                if data is None:
                    log.warning(_ascii_chunk_box(i, [f"No response from {seeder}. Trying next seeder..."]))
                    continue
                log.info(_ascii_chunk_box(i, [f"Received ({len(data)} bytes). Verifying..."]))
                verified = False
                try:
                    verified = self.verify_chunk(data, i)
                except Exception as e:
                    log.warning(_ascii_chunk_box(i, [f"Verification error: {e}"]))

                if not verified:
                    # Log a short hexdump prefix to help diagnose which seeder
                    # is supplying different/corrupted data. Do not log full data.
                    try:
                        prefix = data[:16]
                        hexprefix = prefix.hex()
                        log.debug(f"Chunk {i} prefix from {seeder}: {hexprefix}")
                    except Exception:
                        pass

                if verified:
                    valid_chunk = data
                    log.info(_ascii_chunk_box(i, [f"Result: VERIFIED (from {seeder})"]))
                    self.audit['chunk_success_from'][i] = seeder
                    break
                else:
                    log.warning(_ascii_chunk_box(i, [f"Result: CORRUPTED or INVALID from {seeder}; trying next seeder..."]))
                    self.audit['verification_failures'] += 1
            if valid_chunk is None:
                raise Exception(f"Failed to get valid chunk {i} from any seeder.")
            self.downloaded_chunks[i] = valid_chunk

        return b''.join(self.downloaded_chunks)


def write_chunks_to_dir(chunks, directory='data/recovered_chunks'):
    os.makedirs(directory, exist_ok=True)
    for i, chunk in enumerate(chunks):
        with open(os.path.join(directory, f'chunk_{i}'), 'wb') as f:
            f.write(chunk)
    log.info(f"Wrote {len(chunks)} chunks to {directory}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument('--seeders', nargs='+', required=True, help='Seeder URLs')
    parser.add_argument('--file_path', required=True, help='Original file path to build Merkle tree')
    parser.add_argument('--output', required=True, help='Output file path for reconstructed file')
    parser.add_argument('--become-seeder', action='store_true', help='Start a seeder after successful download serving recovered file')
    parser.add_argument('--reseed-port', type=int, default=6000, help='Port for the reseeder to run on')
    parser.add_argument('--reseed-dir', default='data/recovered_chunks', help='Directory to write recovered chunks for reseeder')
    args = parser.parse_args()

    with open(args.file_path, 'rb') as f:
        chunks = []
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break
            chunks.append(chunk)

    root, tree = build_merkle_tree(chunks)
    proofs = [get_proof(tree, i) for i in range(len(chunks))]

    leecher = Leecher(args.seeders, len(chunks), root, proofs)
    try:
        file_data = leecher.download_file()
    except Exception as e:
        log.error(f"Download aborted: {e}")
        log.info("No output written. Exiting without assembling file.")
        # write partial audit for debugging (optional)
        try:
            audit_path = os.path.join('logs', 'leecher_audit.json')
            os.makedirs(os.path.dirname(audit_path), exist_ok=True)
            with open(audit_path, 'w') as af:
                json.dump(leecher.audit, af, indent=2)
            log.info(f"Partial audit written to {audit_path}")
        except Exception:
            pass
        sys.exit(1)

    with open(args.output, 'wb') as f:
        f.write(file_data)

    log.info(f"File downloaded and saved to {args.output}")

    # compute and log a concise summary (how many chunks each seeder supplied, verification counts)
    try:
        from collections import Counter
        success_from = leecher.audit.get('chunk_success_from', [])
        provided_counts = Counter([s for s in success_from if s])
        total_chunks = len(success_from)
        successful_chunks = sum(1 for s in success_from if s)
        summary = {
            'chunks_per_seeder': dict(provided_counts),
            'total_chunks': total_chunks,
            'successful_chunks': successful_chunks,
            'verification_attempts': leecher.audit.get('verification_attempts', 0),
            'verification_failures': leecher.audit.get('verification_failures', 0),
            'total_requests': leecher.audit.get('total_requests', 0)
        }
        # add to audit
        leecher.audit['summary'] = summary

        # build a pretty multi-line summary for console + log
        summary_lines = [f"Total chunks: {total_chunks}", f"Successful chunks: {successful_chunks}", "Chunks served by seeder:"]
        for seeder, cnt in provided_counts.items():
            summary_lines.append(f"  {seeder} => {cnt}")
        summary_lines.append(f"Verification attempts: {summary['verification_attempts']}")
        summary_lines.append(f"Verification failures: {summary['verification_failures']}")
        summary_lines.append(f"HTTP requests made: {summary['total_requests']}")

        # ASCII box for summary
        header = "┌─ Leecher Summary " + "─" * 30
        footer = "└" + "─" * (len(header) - 1)
        boxed = [header]
        for l in summary_lines:
            boxed.append(f"│ {l}")
        boxed.append(footer)
        log.info("\n".join(boxed))
    except Exception as e:
        log.warning(f"Failed to build summary: {e}")

    # write audit
    audit_path = os.path.join('logs', 'leecher_audit.json')
    os.makedirs(os.path.dirname(audit_path), exist_ok=True)
    with open(audit_path, 'w') as af:
        json.dump(leecher.audit, af, indent=2)
    log.info(f"Audit written to {audit_path}")

    # optionally become a seeder
    if args.become_seeder:
        write_chunks_to_dir(leecher.downloaded_chunks, args.reseed_dir)
        cmd = [sys.executable, 'scripts/seeder.py', '--host', '0.0.0.0', '--port', str(args.reseed_port), '--chunks_dir', args.reseed_dir]
        log.info(f"Starting reseeder with command: {' '.join(cmd)}")
        p = subprocess.Popen(cmd)
        log.info(f"Reseeder started (pid={p.pid}) serving at http://127.0.0.1:{args.reseed_port}")