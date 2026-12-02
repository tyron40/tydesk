#!/usr/bin/env python3
import requests
import json
import time
import subprocess
import platform
import os
import sys
import sqlite3
from datetime import datetime
from cryptography.fernet import Fernet
import hashlib
import socket
import uuid

API_BASE_URL = "http://localhost:5000"
DEVICE_ID = None
iproyal_creds_cache = None

class PrivacyProbe:
    def __init__(self):
        self.device_id = self.get_device_id()
        self.results = {
            "device_id": self.device_id,
            "timestamp": datetime.now().isoformat(),
            "network_tests": {},
            "privacy_checks": {},
            "iproyal_status": {}
        }
    
    def get_device_id(self):
        global DEVICE_ID
        if DEVICE_ID:
            return DEVICE_ID
        
        try:
            with sqlite3.connect("privacy.db") as conn:
                cursor = conn.cursor()
                cursor.execute("CREATE TABLE IF NOT EXISTS device (id TEXT PRIMARY KEY, created TIMESTAMP)")
                cursor.execute("SELECT id FROM device LIMIT 1")
                row = cursor.fetchone()
                if row:
                    DEVICE_ID = row[0]
                    return DEVICE_ID
                
                new_id = str(uuid.uuid4())
                cursor.execute("INSERT INTO device (id, created) VALUES (?, ?)", 
                             (new_id, datetime.now()))
                DEVICE_ID = new_id
                conn.commit()
                return new_id
        except Exception as e:
            return f"device-{socket.gethostname()}-{int(time.time())}"
    
    def get_iproyal_credentials(self, force_refresh=False):
        global iproyal_creds_cache
        
        if iproyal_creds_cache and not force_refresh:
            return iproyal_creds_cache
        
        try:
            url = f"{API_BASE_URL}/api/iproyal/status/{self.device_id}"
            response = requests.get(url, timeout=10)
            if response.status_code == 200:
                status = response.json()
                if status.get('has_credentials'):
                    creds_url = f"{API_BASE_URL}/api/iproyal/credentials?device_id={self.device_id}"
                    cred_response = requests.get(creds_url, timeout=10)
                    if cred_response.status_code == 200:
                        device_creds = cred_response.json().get(self.device_id, {})
                        
                        if device_creds.get('username'):
                            decrypted_creds = {
                                'protocol': device_creds.get('protocol', 'http'),
                                'username': device_creds.get('username'),
                                'password': device_creds.get('password'),
                                'hostname': device_creds.get('hostname', 'geo.iproyal.com'),
                                'port': device_creds.get('port', 12321),
                                'rotation_enabled': device_creds.get('rotation_enabled', True)
                            }
                            iproyal_creds_cache = decrypted_creds
                            return decrypted_creds
        except Exception as e:
            pass
        
        return None
    
    def decrypt_credential_if_needed(self, encrypted_value):
        if not encrypted_value:
            return ""
        
        try:
            if encrypted_value.startswith('gAAAAA'):
                key_path = os.path.join(os.path.dirname(__file__), 'iproyal_key.key')
                if os.path.exists(key_path):
                    with open(key_path, 'rb') as f:
                        key = f.read()
                    cipher = Fernet(key)
                    return cipher.decrypt(encrypted_value.encode()).decode()
        except:
            pass
        
        return encrypted_value
    
    def test_iproyal_connection(self):
        iproyal_status = {
            "connected": False,
            "error": None,
            "ip_address": None,
            "response_time_ms": None,
            "rotation_working": False
        }
        
        creds = self.get_iproyal_credentials()
        if not creds:
            iproyal_status["error"] = "No IPRoyal credentials configured"
            return iproyal_status
        
        try:
            username = self.decrypt_credential_if_needed(creds.get('username'))
            password = self.decrypt_credential_if_needed(creds.get('password'))
            
            proxy_url = f"{creds['protocol']}://{username}:{password}@{creds['hostname']}:{creds['port']}"
            
            proxies = {
                'http': proxy_url,
                'https': proxy_url
            }
            
            test_start = time.time()
            
            response = requests.get(
                'https://ipv4.icanhazip.com',
                proxies=proxies,
                timeout=20,
                headers={'User-Agent': 'Mozilla/5.0'}
            )
            
            test_time = (time.time() - test_start) * 1000
            
            if response.status_code == 200:
                ip_address = response.text.strip()
                iproyal_status["connected"] = True
                iproyal_status["ip_address"] = ip_address
                iproyal_status["response_time_ms"] = round(test_time, 2)
                
                iproyal_status["credentials"] = {
                    "hostname": creds['hostname'],
                    "port": creds['port'],
                    "protocol": creds['protocol'],
                    "has_username": bool(username),
                    "has_password": bool(password)
                }
                
                second_test = requests.get(
                    'https://api.ipify.org?format=json',
                    proxies=proxies,
                    timeout=10
                )
                
                if second_test.status_code == 200:
                    second_ip = second_test.json().get('ip')
                    iproyal_status["rotation_working"] = (ip_address != second_ip)
                    iproyal_status["second_ip"] = second_ip
            
            else:
                iproyal_status["error"] = f"HTTP {response.status_code}"
        
        except requests.exceptions.Timeout:
            iproyal_status["error"] = "Connection timeout"
        except requests.exceptions.ProxyError as e:
            iproyal_status["error"] = f"Proxy error: {str(e)}"
        except requests.exceptions.ConnectionError as e:
            iproyal_status["error"] = f"Connection failed: {str(e)}"
        except Exception as e:
            iproyal_status["error"] = f"Unexpected error: {str(e)}"
        
        return iproyal_status
    
    def test_local_network(self):
        network_info = {
            "timestamp": datetime.now().isoformat(),
            "public_ip": None,
            "public_ip_api": None,
            "dns_leak": [],
            "webrtc_leak": False,
            "http_headers": {}
        }
        
        try:
            public_ip_response = requests.get('https://api.ipify.org?format=json', timeout=10)
            if public_ip_response.status_code == 200:
                network_info["public_ip"] = public_ip_response.json().get('ip')
        except:
            pass
        
        try:
            public_ip_api = requests.get('https://ipv4.icanhazip.com', timeout=10)
            if public_ip_api.status_code == 200:
                network_info["public_ip_api"] = public_ip_api.text.strip()
        except:
            pass
        
        network_info["hostname"] = socket.gethostname()
        network_info["platform"] = platform.platform()
        
        return network_info
    
    def detect_proxy_settings(self):
        proxies = {}
        
        # System proxy detection
        system_proxy = os.environ.get('HTTP_PROXY') or os.environ.get('HTTPS_PROXY')
        if system_proxy:
            proxies["system_proxy"] = system_proxy
        
        # Windows proxy detection
        if platform.system() == 'Windows':
            try:
                import winreg
                reg = winreg.ConnectRegistry(None, winreg.HKEY_CURRENT_USER)
                key_path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
                key = winreg.OpenKey(reg, key_path, 0, winreg.KEY_READ)
                
                proxy_enable, _ = winreg.QueryValueEx(key, "ProxyEnable")
                if proxy_enable == 1:
                    proxy_server, _ = winreg.QueryValueEx(key, "ProxyServer")
                    proxies["windows_proxy"] = proxy_server
                
                winreg.CloseKey(key)
            except:
                pass
        
        return proxies
    
    def submit_results(self):
        try:
            self.results["iproyal_status"] = self.test_iproyal_connection()
            self.results["network_tests"] = self.test_local_network()
            self.results["proxies_detected"] = self.detect_proxy_settings()
            
            url = f"{API_BASE_URL}/api/results"
            headers = {'Content-Type': 'application/json'}
            
            response = requests.post(
                url,
                json=self.results,
                headers=headers,
                timeout=15
            )
            
            return {
                "submitted": response.status_code == 200 or response.status_code == 201,
                "status_code": response.status_code,
                "response": response.json() if response.status_code < 400 else response.text
            }
            
        except Exception as e:
            return {
                "submitted": False,
                "error": str(e)
            }
    
    def get_rotation_status(self):
        try:
            url = f"{API_BASE_URL}/api/iproyal/status/{self.device_id}"
            response = requests.get(url, timeout=5)
            if response.status_code == 200:
                status = response.json()
                return status.get('rotation_enabled', False)
        except:
            return False
        return False
    
    def enable_iproyal_rotation(self):
        try:
            url = f"{API_BASE_URL}/api/iproyal/rotation/{self.device_id}/enable"
            response = requests.post(url, timeout=5)
            return response.status_code == 200
        except:
            return False
    
    def disable_iproyal_rotation(self):
        try:
            url = f"{API_BASE_URL}/api/iproyal/rotation/{self.device_id}/disable"
            response = requests.post(url, timeout=5)
            return response.status_code == 200
        except:
            return False

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='Privacy probe for network diagnostics')
    parser.add_argument('--test-iproyal', action='store_true', help='Test IPRoyal proxy connection')
    parser.add_argument('--enable-rotation', action='store_true', help='Enable IPRoyal rotation')
    parser.add_argument('--disable-rotation', action='store_true', help='Disable IPRoyal rotation')
    parser.add_argument('--submit', action='store_true', help='Submit results to dashboard')
    parser.add_argument('--status', action='store_true', help='Check current status')
    parser.add_argument('--device-id', type=str, help='Specify device ID')
    
    args = parser.parse_args()
    
    if args.device_id:
        global DEVICE_ID
        DEVICE_ID = args.device_id
    
    probe = PrivacyProbe()
    
    if args.test_iproyal:
        print("Testing IPRoyal connection...")
        result = probe.test_iproyal_connection()
        print(json.dumps(result, indent=2))
        
        if result.get("connected"):
            print(f"\n✅ Connected to IPRoyal via {result['credentials']['hostname']}:{result['credentials']['port']}")
            print(f"📡 IP Address: {result['ip_address']}")
            print(f"⚡ Response time: {result['response_time_ms']}ms")
            if result.get("rotation_working"):
                print(f"🔄 Rotation working (different IPs: {result['ip_address']} vs {result.get('second_ip')})")
            else:
                print("⚠️  Rotation not detected (same IP)")
        else:
            print(f"❌ Connection failed: {result.get('error', 'Unknown error')}")
    
    elif args.enable_rotation:
        success = probe.enable_iproyal_rotation()
        if success:
            print("✅ IPRoyal rotation enabled")
        else:
            print("❌ Failed to enable rotation")
    
    elif args.disable_rotation:
        success = probe.disable_iproyal_rotation()
        if success:
            print("✅ IPRoyal rotation disabled")
        else:
            print("❌ Failed to disable rotation")
    
    elif args.status:
        creds = probe.get_iproyal_credentials()
        rotation_status = probe.get_rotation_status()
        
        print(f"Device ID: {probe.device_id}")
        print(f"IPRoyal configured: {'Yes' if creds else 'No'}")
        if creds:
            print(f"Hostname: {creds.get('hostname')}:{creds.get('port')}")
            print(f"Rotation enabled: {creds.get('rotation_enabled', False)}")
        print(f"Dashboard rotation status: {rotation_status}")
    
    elif args.submit:
        print("Running full diagnostic and submitting results...")
        result = probe.submit_results()
        print(json.dumps(result, indent=2))
        
        if result.get("submitted"):
            print("✅ Results submitted successfully to dashboard")
        else:
            print(f"❌ Submission failed: {result.get('error', 'Unknown error')}")
    
    else:
        print(f"Privacy Probe v2.0 - Device: {probe.device_id}")
        print("Usage:")
        print("  python privacy_probe.py --test-iproyal    Test IPRoyal connection")
        print("  python privacy_probe.py --enable-rotation Enable IP rotation")
        print("  python privacy_probe.py --disable-rotation Disable IP rotation")
        print("  python privacy_probe.py --status          Check current status")
        print("  python privacy_probe.py --submit          Run diagnostic and submit to dashboard")

if __name__ == "__main__":
    main()
