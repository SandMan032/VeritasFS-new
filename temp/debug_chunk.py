import hashlib
from scripts.file_processor import CHUNK_SIZE

def sha256(data):
    import hashlib
    return hashlib.sha256(data).hexdigest()

# load chunk_2 from disk
with open('data/chunks/chunk_2','rb') as f:
    disk = f.read()
with open('input/sample.pdf','rb') as f:
    f.seek(CHUNK_SIZE*2)
    orig = f.read(CHUNK_SIZE)

print('CHUNK_SIZE', CHUNK_SIZE)
print('disk len', len(disk))
print('orig len', len(orig))
print('disk sha', sha256(disk))
print('orig sha', sha256(orig))
