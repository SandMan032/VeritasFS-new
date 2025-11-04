import hashlib

def sha256(data):
    return hashlib.sha256(data).digest()

def build_merkle_tree(chunks):
    leaves = [sha256(chunk) for chunk in chunks]
    tree = [leaves]
    while len(tree[-1]) > 1:
        nodes = tree[-1]
        layer = []
        for i in range(0, len(nodes), 2):
            left = nodes[i]
            right = nodes[i+1] if i+1 < len(nodes) else left
            layer.append(sha256(left + right))
        tree.append(layer)
    root = tree[-1][0]
    return root, tree

def get_proof(tree, index):
    proof = []
    for layer in tree[:-1]:
        sibling_index = index ^ 1
        if sibling_index < len(layer):
            proof.append(layer[sibling_index])
        else:
            proof.append(layer[index])
        index //= 2
    return proof

def verify_proof(leaf, proof, root, index):
    hash_val = leaf
    for sibling in proof:
        if index % 2 == 0:
            hash_val = sha256(hash_val + sibling)
        else:
            hash_val = sha256(sibling + hash_val)
        index //= 2
    return hash_val == root