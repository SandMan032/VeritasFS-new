from scripts.file_processor import CHUNK_SIZE
from scripts.merkel_tree import build_merkle_tree, get_proof, verify_proof, sha256

# load chunks from original file
chunks = []
with open('input/sample.pdf','rb') as f:
    while True:
        c = f.read(CHUNK_SIZE)
        if not c:
            break
        chunks.append(c)

root, tree = build_merkle_tree(chunks)
proof = get_proof(tree, 2)
leaf = sha256(chunks[2])
print('root', root.hex())
print('leaf', leaf.hex())
print('proof len', len(proof))
print('verify:', verify_proof(leaf, proof, root, 2))
