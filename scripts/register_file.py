from web3 import Web3
import json
import os
import sys
import argparse
import re

def load_deployed_address():
    # try scripts/../deployed_address.txt then repo root
    p1 = os.path.join(os.path.dirname(__file__), '..', 'deployed_address.txt')
    if os.path.exists(p1):
        with open(p1, 'r') as f:
            return f.read().strip()
    if os.path.exists('deployed_address.txt'):
        with open('deployed_address.txt', 'r') as f:
            return f.read().strip()
    return None

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--file_hash', required=True)
    parser.add_argument('--root_hash', required=True)
    parser.add_argument('--chunk_count', type=int, required=True)
    parser.add_argument('--artifact', default='artifacts/contracts/FileRegistry.sol/FileRegistry.json')
    args = parser.parse_args()

    addr = load_deployed_address()
    if not addr:
        print('Deployed contract address not found. Deploy first with scripts/deploy_contract.py')
        sys.exit(1)

    if not os.path.exists(args.artifact):
        print(f'Artifact not found at {args.artifact}. Run npx hardhat compile')
        sys.exit(1)

    with open(args.artifact, 'r') as af:
        artifact = json.load(af)
    abi = artifact.get('abi') or artifact

    w3 = Web3(Web3.HTTPProvider('http://127.0.0.1:8545'))
    private_key = os.getenv('DEPLOYER_PRIVATE_KEY')
    if not private_key:
        print('Set DEPLOYER_PRIVATE_KEY env var to the deployer private key')
        sys.exit(1)
    private_key = private_key.strip()
    if not private_key.startswith('0x'):
        private_key = '0x' + private_key
    if not re.fullmatch(r'0x[0-9a-fA-F]{64}', private_key):
        print('DEPLOYER_PRIVATE_KEY invalid')
        sys.exit(1)

    acct = w3.eth.account.from_key(private_key)
    nonce = w3.eth.get_transaction_count(acct.address)

    # validate inputs (must be 0x + 64 hex chars for bytes32)
    hex32_re = re.compile(r'^0x[0-9a-fA-F]{64}$')
    if not hex32_re.fullmatch(args.file_hash):
        print('Error: --file_hash must be 0x followed by 64 hex characters')
        sys.exit(1)
    if not hex32_re.fullmatch(args.root_hash):
        print('Error: --root_hash must be 0x followed by 64 hex characters')
        sys.exit(1)

    contract = w3.eth.contract(address=addr, abi=abi)
    # build_transaction is the correct web3.py method name
    txn = contract.functions.registerFile(args.file_hash, args.root_hash, args.chunk_count).build_transaction({
        'from': acct.address,
        'nonce': nonce,
        'gas': 300000,
        'gasPrice': w3.to_wei('20', 'gwei')
    })
    signed = acct.sign_transaction(txn)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    print(f'Sent registerFile tx: {w3.to_hex(tx_hash)}')
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
    print(f'Transaction mined: {receipt.transactionHash.hex()} status={receipt.status}')

if __name__ == '__main__':
    main()
