import argparse
import os
# Import file_processor robustly so the script works when executed directly or as a package
try:
    from scripts.file_processor import chunk_file, save_chunks
except Exception:
    try:
        # when running as a module from repo root
        from file_processor import chunk_file, save_chunks
    except Exception:
        raise

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Prepare chunk files from an input file.')
    parser.add_argument('--file', '-f', required=True, help='Path to input file to chunk')
    parser.add_argument('--chunk-size', '-s', type=int, default=1024, help='Chunk size in bytes')
    parser.add_argument('--outdir', '-o', default='data/chunks', help='Directory to write chunks')
    args = parser.parse_args()

    # patch CHUNK_SIZE in file_processor dynamically
    # patch CHUNK_SIZE in the module we actually imported
    try:
        import scripts.file_processor as fp
    except Exception:
        import file_processor as fp
    fp.CHUNK_SIZE = args.chunk_size

    chunks = chunk_file(args.file)
    save_chunks(chunks, directory=args.outdir)
    print(f"Wrote {len(chunks)} chunks to {args.outdir}")
