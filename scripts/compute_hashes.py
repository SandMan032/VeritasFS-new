import argparse
from merkel_tree import sha256, build_merkle_tree

# Prefer to use the project's chunk size default if available
try:
    from scripts.file_processor import CHUNK_SIZE
except Exception:
    try:
        from file_processor import CHUNK_SIZE
    except Exception:
        CHUNK_SIZE = 1024


def compute(file_path='input/demo_file.txt', chunk_size: int = CHUNK_SIZE):
    chunks = []
    with open(file_path, 'rb') as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            chunks.append(chunk)

    # file hash = sha256 of full file
    with open(file_path, 'rb') as f:
        data = f.read()

    file_hash = sha256(data)
    root, tree = build_merkle_tree(chunks)

    print('file_hash:', '0x' + file_hash.hex())
    print('root_hash:', '0x' + root.hex())
    print('chunk_count:', len(chunks))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--file', default='input/demo_file.txt')
    parser.add_argument('--chunk-size', type=int, default=CHUNK_SIZE, help='Chunk size (bytes)')
    args = parser.parse_args()
    compute(args.file, args.chunk_size)
