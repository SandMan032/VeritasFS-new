from flask import Flask, abort
import os
import argparse
# Import logger robustly so the script works when executed directly or as a package
try:
    # when running as a script: script directory is on sys.path, so plain import should work
    from logger import get_logger
except Exception:
    try:
        # when running as a package: relative import
        from .logger import get_logger
    except Exception:
        # fallback to package import
        from scripts.logger import get_logger

app = Flask(__name__)

log = get_logger('seeder')

chunks = []
corrupted_mode = False

def load_chunks(chunks_dir):
    global chunks
    # Sort chunk files numerically (chunk_0, chunk_1, ...). Using plain
    # lexicographic sort places chunk_10 before chunk_2 which corrupts ordering
    # and will break Merkle verification.
    files = os.listdir(chunks_dir)
    try:
        files = sorted(files, key=lambda n: int(n.split('_')[-1]))
    except Exception:
        files = sorted(files)
    chunks = []
    for f in files:
        with open(os.path.join(chunks_dir, f), 'rb') as file:
            chunks.append(file.read())
    log.info(f"Loaded {len(chunks)} chunks from {chunks_dir}.")


@app.route('/chunk/<int:index>', methods=['GET'])
def serve_chunk(index):
    if index < 0 or index >= len(chunks):
        abort(404)
    chunk = chunks[index]
    if corrupted_mode:
        if index % 3 == 0:
            corrupted_chunk = bytearray(chunk)
            corrupted_chunk[0] ^= 0xFF  # flip first byte to corrupt
            log.warning(f"Serving corrupted chunk {index}")
            return corrupted_chunk
    log.info(f"Serving chunk {index}")
    return chunk

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', default='0.0.0.0')
    parser.add_argument('--port', type=int, default=5000)
    parser.add_argument('--chunks_dir', default='data/chunks')
    parser.add_argument('--corrupted', action='store_true')
    args = parser.parse_args()

    corrupted_mode = args.corrupted
    load_chunks(args.chunks_dir)
    log.info(f"Starting seeder on {args.host}:{args.port} (corrupted={corrupted_mode})")
    app.run(host=args.host, port=args.port)