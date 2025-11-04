import subprocess
import time
import sys
import argparse
import json
import requests
from file_processor import chunk_file, save_chunks

def prepare_chunks():
    chunks = chunk_file('input/demo_file.txt')
    save_chunks(chunks, 'data/chunks')
    print("Chunks prepared.")

def run_seeders(honest_port=5000, corrupt_port=5001):
    # Honest seeder
    p1 = subprocess.Popen([sys.executable, 'scripts/seeder.py', '--host', '0.0.0.0', '--port', str(honest_port), '--chunks_dir', 'data/chunks'])
    # Corrupted seeder
    p2 = subprocess.Popen([sys.executable, 'scripts/seeder.py', '--host', '0.0.0.0', '--port', str(corrupt_port), '--chunks_dir', 'data/chunks', '--corrupted'])
    time.sleep(3)  # Give servers time to start
    return p1, p2

def run_leecher(become_seeder=False, reseed_port=6000, reseed_dir='data/recovered_chunks'):
    seeders = ['http://127.0.0.1:5000', 'http://127.0.0.1:5001']
    command = [sys.executable, 'scripts/leecher.py', '--seeders'] + seeders + [
        '--file_path', 'input/demo_file.txt',
        '--output', 'output/recovered_demo_file.txt'
    ]
    if become_seeder:
        command += ['--become-seeder', '--reseed-port', str(reseed_port), '--reseed-dir', reseed_dir]

    result = subprocess.run(command)
    return result.returncode


def verify_reseeder(port=6000, chunk_index=0):
    url = f'http://127.0.0.1:{port}/chunk/{chunk_index}'
    try:
        r = requests.get(url, timeout=5)
        return r.status_code == 200, r.content if r.status_code == 200 else None
    except Exception:
        return False, None

if __name__=="__main__":
    parser = argparse.ArgumentParser(description='Run demo with seeders and leecher')
    parser.add_argument('--become-seeder', action='store_true', help='Have the leecher become a seeder after download')
    parser.add_argument('--reseed-port', type=int, default=6000, help='Port for reseeder started by leecher')
    parser.add_argument('--show-audit', action='store_true', help='Print leecher audit after run')
    args = parser.parse_args()

    prepare_chunks()
    p1, p2 = run_seeders()
    rc = run_leecher(become_seeder=args.become_seeder, reseed_port=args.reseed_port)

    print(f"Demo finished with return code {rc}")

    # if become-seeder, verify reseeder is responding and show audit
    if args.become_seeder and rc == 0:
        time.sleep(2)
        ok, content = verify_reseeder(port=args.reseed_port, chunk_index=0)
        if ok:
            print(f"Reseeder is up at http://127.0.0.1:{args.reseed_port} and served chunk 0 (size={len(content)} bytes)")
        else:
            print(f"Reseeder did not respond at http://127.0.0.1:{args.reseed_port}")

        if args.show_audit:
            try:
                with open('logs/leecher_audit.json', 'r') as af:
                    audit = json.load(af)
                print('\nLeecher audit summary:')
                print(f"Total requests: {audit.get('total_requests')}")
                print(f"Verification failures: {audit.get('verification_failures')}")
                # list which seeder supplied each chunk
                suppliers = audit.get('chunk_success_from', [])
                for i, s in enumerate(suppliers):
                    print(f" chunk {i}: supplied by {s}")
            except FileNotFoundError:
                print('Audit file not found (logs/leecher_audit.json)')

    p1.terminate()
    p2.terminate()