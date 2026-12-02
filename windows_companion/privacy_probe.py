"""Interactive Windows privacy probe with automatic dashboard credential fetching."""
import getpass
import ipaddress
import json
import time
from urllib.parse import quote
import requests
import privacy_vault
import local_settings

SERVER = "https://zdesk-backup.onrender.com"
TARGET = "https://ipinfo.io/json"
MAX_BODY = 16384

def probe(protocol, username, password):
    if protocol not in ("http", "socks5"):
        raise ValueError("Unsupported protocol")
    scheme = "http" if protocol == "http" else "socks5h"
    port = 12321 if protocol == "http" else 32325
    proxy = f"{scheme}://{quote(username, safe='')}:{quote(password, safe='')}@geo.iproyal.com:{port}"
    start = time.monotonic()
    with requests.Session() as session:
        session.trust_env = False
        with session.get(TARGET, proxies={"https": proxy}, timeout=(8, 8),
                         allow_redirects=False, stream=True, verify=True) as response:
            if response.status_code != 200:
                raise ValueError("Diagnostic endpoint did not return HTTP 200")
            body = bytearray()
            for chunk in response.iter_content(1024):
                if time.monotonic() - start > 25 or len(body) + len(chunk) > MAX_BODY:
                    raise ValueError("Diagnostic response exceeded limits")
                body.extend(chunk)
            data = json.loads(body)
            address = str(ipaddress.ip_address(data["ip"]))
            location = " ".join(str(data.get(k, ""))[:100] for k in ("city", "region", "country"))
            return (f"Proxy HTTPS verified • {round((time.monotonic()-start)*1000)} ms\n"
                    f"Exit IP: {address}\nLocation: {location}\n"
                    f"TLS certificate and hostname: verified by Requests trust store\n"
                    f"Response body: {len(body)} bytes (excludes transport overhead)")

def run_test_and_report(device_id, token, protocol, username, password, server_url):
    try:
        report = probe(protocol, username, password)
        success = True
    except Exception as exc:
        report = f"Test failed: {type(exc).__name__}: {exc}"
        success = False
    
    print(f"\n{report}\n")
    
    try:
        with requests.Session() as session:
            session.trust_env = False
            response = session.post(
                f"{server_url}/api/devices/{quote(device_id, safe='')}/privacy-results",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "protocol": protocol,
                    "success": success,
                    "report": report[:4096]
                },
                timeout=(8, 8)
            )
            
            if response.status_code == 204:
                print("✓ Result automatically submitted to dashboard")
            else:
                print(f"✗ Dashboard submission failed: HTTP {response.status_code}")
    except Exception:
        print("✗ Dashboard unavailable")
    
    return 0 if success else 1

def main():
    print("ZDesk Windows local privacy diagnostic")
    print("One HTTPS request through IPRoyal; no system proxy or mirroring changes.")
    
    device_id = None
    token = None
    server_url = SERVER
    
    try:
        saved = local_settings.load()
        if saved:
            device_id = saved.get('id')
            token = saved.get('token')
            server_url = saved.get('url', SERVER)
            
            with requests.Session() as session:
                session.trust_env = False
                response = session.get(
                    f"{server_url}/api/iproyal/status/{device_id}",
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=(5, 5)
                )
                
                if response.status_code == 200:
                    status = response.json()
                    if status.get('has_credentials'):
                        cred_response = session.get(
                            f"{server_url}/api/iproyal/credentials?device_id={device_id}",
                            headers={"Authorization": f"Bearer {token}"},
                            timeout=(5, 5)
                        )
                        
                        if cred_response.status_code == 200:
                            creds = cred_response.json()
                            if isinstance(creds, dict) and creds.get(device_id):
                                device_creds = creds[device_id]
                                protocol = device_creds.get('protocol')
                                username = device_creds.get('username')
                                password = device_creds.get('password')
                                
                                print("Using IPRoyal credentials from dashboard")
                                print(f"Protocol: {protocol}")
                                print(f"Rotation: {'Enabled' if device_creds.get('rotation_enabled') else 'Disabled'}")
                                print("Running diagnostic...")
                                
                                return run_test_and_report(device_id, token, protocol, username, password, server_url)
    except Exception:
        pass
    
    print("\nDashboard credentials not available. Manual mode:")
    action = input("Profile: [n]ew, [l]oad saved, [f]orget saved (default new): ").strip().lower()
    if action == "f":
        try:
            privacy_vault.forget()
            print("Saved profile removed.")
            return 0
        except Exception:
            print("Could not remove saved profile.")
            return 2
    if action == "l":
        try:
            profile = privacy_vault.load()
            if profile is None:
                print("No saved profile.")
                return 2
            protocol, username, password = (profile[k] for k in ("protocol", "username", "password"))
            del profile
        except Exception:
            print("Unable to decrypt saved profile under this Windows account.")
            return 2
    elif action in ("", "n"):
        protocol = input("Protocol (http/socks5): ").strip().lower()
        if protocol not in ("http", "socks5"):
            print("Unsupported protocol.")
            return 2
        username = getpass.getpass("Provider-generated proxy username: ")
        password = getpass.getpass("Proxy password: ")
        if not username or not password:
            print("Credentials required.")
            return 2
        if input("Save this profile using Windows DPAPI? [y/N] ").strip().lower() == "y":
            try:
                privacy_vault.save(protocol, username, password)
            except Exception:
                print("Unable to save encrypted profile; no plaintext fallback.")
                return 2
    else:
        print("Unknown profile action.")
        return 2
    if input("Run this one diagnostic? [y/N] ").strip().lower() != "y":
        return 0
    try:
        report = probe(protocol, username, password)
        success = True
    except Exception as exc:
        report = "Test failed: " + type(exc).__name__ + ". Check credentials and connectivity."
        success = False
    finally:
        del username, password
    print(report)
    if input("Submit result to paired ZDesk Backup dashboard? [y/N] ").strip().lower() == "y":
        identity = input("Existing paired device ID: ").strip()
        token = getpass.getpass("Existing device authentication token: ")
        if not identity or not token or len(identity) > 128:
            print("Missing or invalid pairing details.")
            return 2
        try:
            with requests.Session() as session:
                session.trust_env = False
                response = session.post(SERVER + "/api/devices/" + quote(identity, safe="") + "/privacy-results",
                    headers={"Authorization": "Bearer " + token},
                    json={"protocol": protocol, "success": success, "report": report},
                    timeout=(8, 8), allow_redirects=False)
                if response.status_code != 204:
                    print("Report rejected: HTTP", response.status_code)
                    return 2
                print("Report saved.")
        except requests.RequestException:
            print("Dashboard upload unavailable.")
            return 2
        finally:
            del token
    return 0 if success else 1

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyboardInterrupt, EOFError):
        raise SystemExit(130)
