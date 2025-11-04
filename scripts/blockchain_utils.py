from web3 import Web3
import json

class BlockchainUtils:
    def __init__(self, web3_provider_url, contract_address, abi_path):
        self.w3 = Web3(Web3.HTTPProvider(web3_provider_url))
        with open(abi_path, 'r') as f:
            self.abi = json.load(f)
        self.contract = self.w3.eth.contract(address=contract_address, abi=self.abi)
    
    def register_file(self, private_key, file_hash, root_hash, chunk_count):
        acct = self.w3.eth.account.from_key(private_key)
        nonce = self.w3.eth.get_transaction_count(acct.address)
        tx = self.contract.functions.registerFile(file_hash, root_hash, chunk_count).buildTransaction({
            'nonce': nonce,
            'from': acct.address,
            'gas': 300000,
            'gasPrice': self.w3.toWei('20', 'gwei')
        })
        signed_tx = acct.sign_transaction(tx)
        tx_hash = self.w3.eth.send_raw_transaction(signed_tx.rawTransaction)
        receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash)
        return receipt
    
    def get_file_metadata(self, file_hash):
        return self.contract.functions.getFile(file_hash).call()