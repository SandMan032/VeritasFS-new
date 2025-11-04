from web3 import Web3
import json
import os
import sys
import re

def deploy_contract(w3, contract_interface, private_key):
    acct = w3.eth.account.from_key(private_key)
    nonce = w3.eth.get_transaction_count(acct.address)
    
    contract = w3.eth.contract(abi=contract_interface['abi'], bytecode=contract_interface['bytecode'])
    
    txn = contract.constructor().build_transaction({
        'from': acct.address,
        'nonce': nonce,
        'gas': 3000000,
        'gasPrice': w3.to_wei('20', 'gwei')
    })
    
    signed_txn = acct.sign_transaction(txn)
    tx_hash = w3.eth.send_raw_transaction(signed_txn.raw_transaction)
    print(f"Deploying contract, tx hash: {w3.to_hex(tx_hash)}")
    
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
    print(f"Contract deployed at address: {receipt.contractAddress}")
    # persist deployed address for later use
    addr_path = os.path.join(os.path.dirname(__file__), '..', 'deployed_address.txt')
    try:
        with open(addr_path, 'w') as af:
            af.write(receipt.contractAddress)
        print(f"Wrote deployed address to {addr_path}")
    except Exception:
        # fallback to repo root
        with open('deployed_address.txt', 'w') as af:
            af.write(receipt.contractAddress)
        print("Wrote deployed address to deployed_address.txt")
    return receipt.contractAddress

if __name__ == "__main__":
    w3 = Web3(Web3.HTTPProvider("http://127.0.0.1:8545"))

    # Adjust this path if your artifacts are in a different place
    artifact_path = 'artifacts/contracts/FileRegistry.sol/FileRegistry.json'
    
    if not os.path.exists(artifact_path):
        print(f"Contract artifact not found at path: {artifact_path}")
        print("Please compile your contracts first with 'npx hardhat compile'.")
        sys.exit(1)

    with open(artifact_path) as f:
        contract_interface = json.load(f)

    PRIVATE_KEY = os.getenv('DEPLOYER_PRIVATE_KEY')
    if not PRIVATE_KEY:
        print("Error: Please set your DEPLOYER_PRIVATE_KEY environment variable before running the script.")
        sys.exit(1)

    # Be permissive with accidental whitespace and ensure 0x prefix
    PRIVATE_KEY = PRIVATE_KEY.strip()
    if not PRIVATE_KEY.startswith('0x'):
        PRIVATE_KEY = '0x' + PRIVATE_KEY

    # Validate that the key is a 32-byte hex string (0x + 64 hex chars)
    if not re.fullmatch(r'0x[0-9a-fA-F]{64}', PRIVATE_KEY):
        print("Error: DEPLOYER_PRIVATE_KEY does not appear to be a valid 32-byte hex string.\n" \
              "Make sure it's the raw private key (hex), e.g. 0x0123...abcd with no spaces).")
        sys.exit(1)

    deploy_contract(w3, contract_interface, PRIVATE_KEY)