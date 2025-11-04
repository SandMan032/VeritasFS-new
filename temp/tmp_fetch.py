import requests
r = requests.get('http://127.0.0.1:5000/chunk/2', timeout=5)
print('status', r.status_code, 'len', len(r.content))
with open('data/chunks/chunk_2','rb') as f:
    disk = f.read()
print('equal', r.content==disk)
print('first16', r.content[:16].hex())
print('disk16', disk[:16].hex())
