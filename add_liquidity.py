import os, json
from web3 import Web3

PRIVATE_KEY = os.environ.get('PRIVATE_KEY')
if not PRIVATE_KEY:
    raise SystemExit('PRIVATE_KEY env var required')

w3 = Web3(Web3.HTTPProvider('https://bsc-dataseed.binance.org/'))
acct = w3.eth.account.from_key(PRIVATE_KEY)
addr = acct.address

ROUTER = '0x10ED43C718714eb63d5aA57B78B54704E256024E'
FACTORY = '0xcA143Ce32Fe78f1f7019d7d551a6402fC5350c73'
ARK = '0xCae117ca6Bc8A341D2E7207F30E180f0e5618B9D'
NBARK = '0x37B31BFDCcDa6995920F4CD9Ca2FC06c86896e9C'

erc20_abi = [
    {'constant':False,'inputs':[{'name':'spender','type':'address'},{'name':'amount','type':'uint256'}],'name':'approve','outputs':[{'name':'','type':'bool'}],'type':'function'},
    {'constant':True,'inputs':[{'name':'','type':'address'},{'name':'','type':'address'}],'name':'allowance','outputs':[{'name':'','type':'uint256'}],'type':'function'},
    {'constant':True,'inputs':[{'name':'','type':'address'}],'name':'balanceOf','outputs':[{'name':'','type':'uint256'}],'type':'function'},
    {'constant':True,'inputs':[],'name':'decimals','outputs':[{'name':'','type':'uint8'}],'type':'function'},
]

router_abi = [
    {'constant':False,'inputs':[
        {'name':'tokenA','type':'address'},
        {'name':'tokenB','type':'address'},
        {'name':'amountADesired','type':'uint256'},
        {'name':'amountBDesired','type':'uint256'},
        {'name':'amountAMin','type':'uint256'},
        {'name':'amountBMin','type':'uint256'},
        {'name':'to','type':'address'},
        {'name':'deadline','type':'uint256'},
    ],'name':'addLiquidity','outputs':[
        {'name':'amountA','type':'uint256'},
        {'name':'amountB','type':'uint256'},
        {'name':'liquidity','type':'uint256'},
    ],'type':'function'},
]

factory_abi = [
    {'constant':True,'inputs':[{'name':'','type':'address'},{'name':'','type':'address'}],'name':'getPair','outputs':[{'name':'','type':'address'}],'type':'function'},
]

pair_abi = [
    {'constant':True,'inputs':[],'name':'token0','outputs':[{'name':'','type':'address'}],'type':'function'},
    {'constant':True,'inputs':[],'name':'token1','outputs':[{'name':'','type':'address'}],'type':'function'},
    {'constant':True,'inputs':[],'name':'getReserves','outputs':[
        {'name':'_reserve0','type':'uint256'},
        {'name':'_reserve1','type':'uint256'},
        {'name':'_blockTimestampLast','type':'uint32'},
    ],'type':'function'},
    {'constant':True,'inputs':[{'name':'','type':'address'}],'name':'balanceOf','outputs':[{'name':'','type':'uint256'}],'type':'function'},
    {'constant':True,'inputs':[],'name':'totalSupply','outputs':[{'name':'','type':'uint256'}],'type':'function'},
]

nbark = w3.eth.contract(address=NBARK, abi=erc20_abi)
ark = w3.eth.contract(address=ARK, abi=erc20_abi)
router = w3.eth.contract(address=ROUTER, abi=router_abi)
factory = w3.eth.contract(address=FACTORY, abi=factory_abi)

DECIMALS = 18
NBARK_AMOUNT = 7_800_000 * 10**DECIMALS  # 7.8M NBARK
ARK_AMOUNT = 1 * 10**DECIMALS             # 1 ARK

def send_tx(tx):
    tx['nonce'] = w3.eth.get_transaction_count(addr)
    tx['chainId'] = 56
    tx['gasPrice'] = w3.to_wei(0.1, 'gwei')
    # Estimate gas with buffer
    est = w3.eth.estimate_gas(tx)
    tx['gas'] = int(est * 1.3)
    signed = w3.eth.account.sign_transaction(tx, PRIVATE_KEY)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
    return tx_hash.hex(), receipt

# Step 1: Approve NBARK
print('=== Step 1: Approve NBARK ===')
if nbark.functions.allowance(addr, ROUTER).call() < NBARK_AMOUNT:
    tx = nbark.functions.approve(ROUTER, NBARK_AMOUNT).build_transaction({
        'from': addr, 'nonce': 0, 'chainId': 56, 'gas': 100000, 'gasPrice': w3.to_wei(0.1, 'gwei')
    })
    h, r = send_tx(tx)
    print(f'Approve NBARK: status={r["status"]}, gas={r["gasUsed"]}, tx={h}')
else:
    print('NBARK already approved')

# Step 2: Approve ARK
print('=== Step 2: Approve ARK ===')
if ark.functions.allowance(addr, ROUTER).call() < ARK_AMOUNT:
    tx = ark.functions.approve(ROUTER, ARK_AMOUNT).build_transaction({
        'from': addr, 'nonce': 0, 'chainId': 56, 'gas': 100000, 'gasPrice': w3.to_wei(0.1, 'gwei')
    })
    h, r = send_tx(tx)
    print(f'Approve ARK: status={r["status"]}, gas={r["gasUsed"]}, tx={h}')
else:
    print('ARK already approved')

# Step 3: Add Liquidity
print('=== Step 3: Add Liquidity (NBARK/ARK) ===')
deadline = w3.eth.get_transaction_count(addr) + 1000  # rough
# Use block timestamp + 20 min
latest = w3.eth.get_block('latest')
deadline = latest['timestamp'] + 1200

# 5% slippage tolerance
AMIN = int(NBARK_AMOUNT * 0.95)
BMIN = int(ARK_AMOUNT * 0.95)

tx = router.functions.addLiquidity(
    NBARK, ARK,
    NBARK_AMOUNT, ARK_AMOUNT,
    AMIN, BMIN,
    addr, deadline
).build_transaction({
    'from': addr, 'nonce': 0, 'chainId': 56, 'gas': 500000, 'gasPrice': w3.to_wei(0.1, 'gwei')
})
h, r = send_tx(tx)
print(f'Add Liquidity: status={r["status"]}, gas={r["gasUsed"]}, tx={h}')

if r['status'] != 1:
    print('FAILED!')
    exit(1)

# Step 4: Verify
print('\n=== Verification ===')
pair_addr = factory.functions.getPair(NBARK, ARK).call()
print(f'Pair address: {pair_addr}')

if pair_addr != '0x0000000000000000000000000000000000000000':
    pair = w3.eth.contract(address=pair_addr, abi=pair_abi)
    t0 = pair.functions.token0().call()
    t1 = pair.functions.token1().call()
    res = pair.functions.getReserves().call()
    lp_bal = pair.functions.balanceOf(addr).call()
    lp_total = pair.functions.totalSupply().call()
    
    r0 = res[0] / 10**DECIMALS
    r1 = res[1] / 10**DECIMALS
    
    print(f'token0: {t0}')
    print(f'token1: {t1}')
    print(f'Reserve0: {r0:,.2f}')
    print(f'Reserve1: {r1:,.6f}')
    print(f'LP balance: {lp_bal / 10**DECIMALS:,.6f}')
    print(f'LP total: {lp_total / 10**DECIMALS:,.6f}')
    print(f'LP ownership: {lp_bal/lp_total*100:.2f}%')
    
    # Remaining balances
    nbark_bal = nbark.functions.balanceOf(addr).call() / 10**DECIMALS
    ark_bal = ark.functions.balanceOf(addr).call() / 10**DECIMALS
    bnb_bal = w3.from_wei(w3.eth.get_balance(addr), 'ether')
    print(f'\nRemaining NBARK: {nbark_bal:,.0f}')
    print(f'Remaining ARK: {ark_bal:.6f}')
    print(f'Remaining BNB: {bnb_bal:.6f}')

print('\n=== DONE ===')
