import re

def validate_wallet(target: str):
    """
    Validates if a given string is a plausible cryptocurrency wallet address
    for common chains (BTC, ETH, SOL).

    Args:
        target (str): The target string to check.

    Returns:
        tuple: (is_valid (bool), chain (str or None), message (str))
    """
    
    # Bitcoin (BTC)
    # P2PKH: Starts with 1, length 26-35 alphanumeric
    # P2SH: Starts with 3, length 26-35 alphanumeric
    # Bech32: Starts with bc1, length 42-62 alphanumeric
    btc_p2pkh = r"^1[a-km-zA-HJ-NP-Z1-9]{25,34}$"
    btc_p2sh = r"^3[a-km-zA-HJ-NP-Z1-9]{25,34}$"
    btc_bech32 = r"^bc1[a-zA-HJ-NP-Z0-9]{39,59}$"

    if re.match(btc_p2pkh, target) or re.match(btc_p2sh, target) or re.match(btc_bech32, target):
        return True, "BTC", "Valid Bitcoin address format detected."

    # Ethereum (ETH)
    # Starts with 0x, followed by 40 hex characters
    eth_regex = r"^0x[a-fA-F0-9]{40}$"
    if re.match(eth_regex, target):
        return True, "ETH", "Valid Ethereum address format detected."

    # Solana (SOL)
    # Base58 characters, length 32-44
    # Simple regex for Base58 characters (approximated as alphanumeric excluding 0OIl)
    # However, strict Base58 is hard with just regex, so we'll do length + alphanumeric check
    sol_regex = r"^[1-9A-HJ-NP-Za-km-z]{32,44}$" 
    if re.match(sol_regex, target):
        return True, "SOL", "Valid Solana address format detected."
        
    return False, None, "Target does not match known wallet formats (BTC, ETH, SOL)."
