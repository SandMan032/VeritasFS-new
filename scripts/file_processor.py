import os

CHUNK_SIZE = 256  # 256 bytes per chunk

def chunk_file(file_path='input/demo_file.txt'):
    chunks = []
    with open(file_path, 'rb') as f:
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break
            chunks.append(chunk)
    return chunks

def save_chunks(chunks, directory='data/chunks'):
    # Ensure the output directory exists and is cleaned of stale chunk files
    if os.path.exists(directory):
        # remove existing files in the directory to avoid stale chunks from previous runs
        for entry in os.listdir(directory):
            entry_path = os.path.join(directory, entry)
            try:
                if os.path.isfile(entry_path):
                    os.remove(entry_path)
            except Exception:
                # ignore removal errors
                pass
    else:
        os.makedirs(directory, exist_ok=True)

    for i, chunk in enumerate(chunks):
        with open(os.path.join(directory, f'chunk_{i}'), 'wb') as f:
            f.write(chunk)