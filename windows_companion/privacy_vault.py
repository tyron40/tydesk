"""Central IPRoyal credential vault with DPAPI protection."""
import json, os, sys
from pathlib import Path
import base64

ROOT = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'ZDesk'
CREDENTIALS_FILE = ROOT / 'iproyal_credentials.dat'

def load_credentials():
    """Load encrypted IPRoyal credentials for all devices."""
    if os.name != 'nt' or not CREDENTIALS_FILE.exists():
        return {}
    
    try:
        import win32crypt
        blob = CREDENTIALS_FILE.read_bytes()
        decrypted = win32crypt.CryptUnprotectData(blob, None, None, None, 0)[1]
        return json.loads(decrypted)
    except Exception:
        return {}

def save_credentials(credentials):
    """Save encrypted IPRoyal credentials."""
    if os.name != 'nt':
        raise RuntimeError('Central credential storage requires Windows DPAPI.')
    
    import win32crypt
    ROOT.mkdir(parents=True, exist_ok=True)
    blob = win32crypt.CryptProtectData(
        json.dumps(credentials).encode(),
        'ZDesk IPRoyal credentials',
        None, None, None, 0
    )
    temp = ROOT / 'iproyal_credentials.tmp'
    temp.write_bytes(blob)
    temp.replace(CREDENTIALS_FILE)

def get_device_credentials(device_id=None):
    """Get IPRoyal credentials for specific device or all devices."""
    creds = load_credentials()
    if device_id:
        return creds.get(device_id, {}).copy()
    return creds.copy()

def set_device_credentials(device_id, protocol, username, password, rotation_enabled=False):
    """Set IPRoyal credentials for a device."""
    creds = load_credentials()
    creds[device_id] = {
        'protocol': protocol,
        'username': username,
        'password': password,
        'rotation_enabled': rotation_enabled,
        'updated': time.time()
    }
    save_credentials(creds)

def delete_device_credentials(device_id):
    """Delete IPRoyal credentials for a device."""
    creds = load_credentials()
    if device_id in creds:
        del creds[device_id]
        save_credentials(creds)

def push_to_all_devices(protocol, username, password, rotation_enabled=False):
    """Push credentials to all connected devices."""
    creds = load_credentials()
    for device_id in list(creds.keys()):
        creds[device_id] = {
            'protocol': protocol,
            'username': username,
            'password': password,
            'rotation_enabled': rotation_enabled,
            'updated': time.time()
        }
    save_credentials(creds)

# Import time for timestamps
import time
