import os, json
from web3 import Web3

PRIVATE_KEY = os.environ.get('PRIVATE_KEY')
if not PRIVATE_KEY:
    raise SystemExit('PRIVATE_KEY env var required')

RPC = 'https://bsc-dataseed.binance.org/'
w3 = Web3(Web3.HTTPProvider(RPC))
if not w3.is_connected():
    raise SystemExit('Cannot connect to BSC RPC')

acct = w3.eth.account.from_key(PRIVATE_KEY)
signer = acct.address
balance = w3.eth.get_balance(signer)
print(f'Signer: {signer}')
print(f'BNB balance: {w3.from_wei(balance, "ether")} BNB')
print(f'Chain ID: {w3.eth.chain_id}')

# Standard BEP-20 fixed supply, no mint, no burn, no tax, owner keeps authority
# OpenZeppelin-style minimal ERC-20
contract_src = '''
// SPDX-License-Identifier: MIT
pragma solidity ^0.8.19;

contract NBARK {
    string public name = "Most Powerful Bull Horse";
    string public symbol = "NBARK";
    uint8 public decimals = 18;
    uint256 public totalSupply;

    address public owner;
    bool public mintingFinished = false;

    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    event Transfer(address indexed from, address indexed to, uint256 value);
    event Approval(address indexed owner, address indexed spender, uint256 value);
    event OwnershipTransferred(address indexed previousOwner, address indexed newOwner);

    modifier onlyOwner() {
        require(msg.sender == owner, "Not owner");
        _;
    }

    constructor() {
        owner = msg.sender;
        totalSupply = 13000000 * 10**18;
        balanceOf[msg.sender] = totalSupply;
        emit Transfer(address(0), msg.sender, totalSupply);
        emit OwnershipTransferred(address(0), msg.sender);
    }

    function transfer(address to, uint256 value) public returns (bool) {
        require(to != address(0), "Zero address");
        require(balanceOf[msg.sender] >= value, "Insufficient balance");
        balanceOf[msg.sender] -= value;
        balanceOf[to] += value;
        emit Transfer(msg.sender, to, value);
        return true;
    }

    function approve(address spender, uint256 value) public returns (bool) {
        allowance[msg.sender][spender] = value;
        emit Approval(msg.sender, spender, value);
        return true;
    }

    function transferFrom(address from, address to, uint256 value) public returns (bool) {
        require(to != address(0), "Zero address");
        require(balanceOf[from] >= value, "Insufficient balance");
        require(allowance[from][msg.sender] >= value, "Insufficient allowance");
        balanceOf[from] -= value;
        balanceOf[to] += value;
        allowance[from][msg.sender] -= value;
        emit Transfer(from, to, value);
        return true;
    }

    function transferOwnership(address newOwner) public onlyOwner {
        require(newOwner != address(0), "Zero address");
        emit OwnershipTransferred(owner, newOwner);
        owner = newOwner;
    }
}
'''

# Compile with solcx
try:
    import solcx
except ImportError:
    os.system('pip install py-solc-x 2>/dev/null')
    import solcx

solcx.install_solc('0.8.19')
compiled = solcx.compile_source(contract_src, output_values=['abi', 'bin'])
contract_id = '<stdin>:NBARK'
abi = compiled[contract_id]['abi']
bytecode = compiled[contract_id]['bin']

print(f'\nABI functions: {[x["name"] for x in abi if x["type"]=="function"]}')

# Deploy
NBARK = w3.eth.contract(abi=abi, bytecode=bytecode)
nonce = w3.eth.get_transaction_count(signer)
gas_estimate = w3.eth.estimate_gas({
    'from': signer,
    'data': NBARK.constructor().build_transaction({'from': signer, 'nonce': nonce, 'gasPrice': w3.eth.gas_price, 'chainId': w3.eth.chain_id})['data'],
    'value': 0,
})
gas_limit = int(gas_estimate * 1.2)
gas_price = w3.eth.gas_price
total_gas_cost = gas_limit * gas_price
print(f'\nGas estimate: {gas_estimate}')
print(f'Gas limit (1.2x): {gas_limit}')
print(f'Gas price: {w3.from_wei(gas_price, "gwei")} gwei')
print(f'Total gas cost: {w3.from_wei(total_gas_cost, "ether")} BNB')
print(f'Balance after deploy: {w3.from_wei(balance - total_gas_cost, "ether")} BNB')

if balance < total_gas_cost:
    raise SystemExit('INSUFFICIENT BNB for gas!')

# Build and sign
tx = NBARK.constructor().build_transaction({
    'from': signer,
    'nonce': nonce,
    'gas': gas_limit,
    'gasPrice': gas_price,
    'chainId': w3.eth.chain_id,
})

signed = w3.eth.account.sign_transaction(tx, PRIVATE_KEY)
print('\nBroadcasting deployment tx...')
tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
print(f'Tx hash: {tx_hash.hex()}')

print('Waiting for receipt...')
receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
print(f'\n=== Receipt ===')
print(f'Status: {"SUCCESS" if receipt["status"] == 1 else "FAILED"}')
print(f'Contract address: {receipt["contractAddress"]}')
print(f'Block: {receipt["blockNumber"]}')
print(f'Gas used: {receipt["gasUsed"]}')
print(f'Gas cost: {w3.from_wei(receipt["gasUsed"] * gas_price, "ether")} BNB')

if receipt['status'] != 1:
    raise SystemExit('DEPLOY FAILED!')

# Verify
contract = w3.eth.contract(address=receipt['contractAddress'], abi=abi)
print(f'\n=== Verification ===')
print(f'Name: {contract.functions.name().call()}')
print(f'Symbol: {contract.functions.symbol().call()}')
print(f'Decimals: {contract.functions.decimals().call()}')
print(f'Total Supply: {contract.functions.totalSupply().call() / 10**18}')
print(f'Owner: {contract.functions.owner().call()}')
print(f'Owner balance: {contract.functions.balanceOf(signer).call() / 10**18}')

# Save abi for later
with open('/app/workspace/nbark-whitepaper/NBARK_abi.json', 'w') as f:
    json.dump(abi, f, indent=2)

print(f'\nABI saved to /app/workspace/nbark-whitepaper/NBARK_abi.json')
print('\n=== DEPLOY COMPLETE ===')
