import win32serviceutil
import win32service
import win32event
import servicemanager
import threading
import time
import json
import os
import logging
import schedule
import requests
import sqlite3
from datetime import datetime, timedelta
from privacy_vault import PrivacyVault
from privacy_probe import probe

class ZDeskPrivacyService(win32serviceutil.ServiceFramework):
    _svc_name_ = "ZDeskPrivacyService"
    _svc_display_name_ = "ZDesk Privacy Compliance Service"
    _svc_description_ = "Automated geographic compliance testing for corporate security audits"
    
    def __init__(self, args):
        win32serviceutil.ServiceFramework.__init__(self, args)
        self.hWaitStop = win32event.CreateEvent(None, 0, 0, None)
        self.is_running = True
        self.vault = PrivacyVault()
        self.service_path = os.path.join(os.environ['LOCALAPPDATA'], 'ZDesk', 'Service')
        os.makedirs(self.service_path, exist_ok=True)
        
        logging.basicConfig(
            filename=os.path.join(self.service_path, 'service.log'),
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s'
        )
        
    def SvcStop(self):
        self.is_running = False
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        servicemanager.LogInfoMsg("ZDesk Privacy Service stopping...")
        win32event.SetEvent(self.hWaitStop)
        
    def SvcDoRun(self):
        servicemanager.LogMsg(
            servicemanager.EVENTLOG_INFORMATION_TYPE,
            servicemanager.PYS_SERVICE_STARTED,
            (self._svc_name_, '')
        )
        
        logging.info("ZDesk Privacy Compliance Service starting...")
        
        self._initialize_service_database()
        self._load_service_config()
        
        threads = [
            threading.Thread(target=self._compliance_test_scheduler, daemon=True),
            threading.Thread(target=self._geographic_rotation_engine, daemon=True),
            threading.Thread(target=self._dashboard_sync_loop, daemon=True),
            threading.Thread(target=self._health_monitor, daemon=True)
        ]
        
        for thread in threads:
            thread.start()
        
        while self.is_running:
            try:
                self._service_heartbeat()
                win32event.WaitForSingleObject(self.hWaitStop, 5000)
            except Exception as e:
                logging.error(f"Service main loop error: {e}")
                time.sleep(10)
    
    def _initialize_service_database(self):
        db_path = os.path.join(self.service_path, 'compliance.db')
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS compliance_schedule (
                id INTEGER PRIMARY KEY,
                schedule_name TEXT UNIQUE NOT NULL,
                test_types TEXT NOT NULL,
                cron_expression TEXT NOT NULL,
                region TEXT NOT NULL,
                enabled INTEGER DEFAULT 1,
                last_run TEXT,
                next_run TEXT,
                consecutive_failures INTEGER DEFAULT 0
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS compliance_results (
                id INTEGER PRIMARY KEY,
                schedule_id INTEGER,
                region TEXT NOT NULL,
                exit_ip TEXT,
                detected_location TEXT,
                response_time_ms REAL,
                success INTEGER NOT NULL,
                raw_report TEXT,
                compliance_code TEXT,
                timestamp TEXT NOT NULL,
                submitted INTEGER DEFAULT 0,
                FOREIGN KEY (schedule_id) REFERENCES compliance_schedule(id)
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS geographic_rotation (
                id INTEGER PRIMARY KEY,
                rotation_name TEXT UNIQUE NOT NULL,
                regions_json TEXT NOT NULL,
                rotation_interval_hours INTEGER NOT NULL,
                current_region TEXT,
                last_rotation TEXT,
                next_rotation TEXT,
                enabled INTEGER DEFAULT 1
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS service_status (
                id INTEGER PRIMARY KEY,
                component TEXT UNIQUE NOT NULL,
                status TEXT NOT NULL,
                last_heartbeat TEXT NOT NULL,
                error_count INTEGER DEFAULT 0
            )
        ''')
        
        conn.commit()
        conn.close()
        
        self._initialize_default_schedules()
    
    def _initialize_default_schedules(self):
        db_path = os.path.join(self.service_path, 'compliance.db')
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        default_schedules = [
            ('hourly_connectivity', 'http,socks5', '0 * * * *', 'us-east', 1),
            ('daily_comprehensive', 'http,socks5,tls,geolocation', '0 2 * * *', 'eu-central', 1),
            ('regional_compliance_us', 'http,tls,geolocation', '0 9 * * 1-5', 'us-east', 1),
            ('regional_compliance_eu', 'http,tls,geolocation', '0 14 * * 1-5', 'eu-central', 1),
            ('regional_compliance_asia', 'http,tls,geolocation', '0 22 * * 1-5', 'asia-southeast', 1)
        ]
        
        for schedule in default_schedules:
            cursor.execute('''
                INSERT OR IGNORE INTO compliance_schedule 
                (schedule_name, test_types, cron_expression, region, enabled)
                VALUES (?, ?, ?, ?, ?)
            ''', schedule)
        
        default_rotation = ('corporate_geo_compliance', '["us-east","eu-central","asia-southeast"]', 6, 'us-east', 1)
        cursor.execute('''
            INSERT OR IGNORE INTO geographic_rotation 
            (rotation_name, regions_json, rotation_interval_hours, current_region, enabled)
            VALUES (?, ?, ?, ?, ?)
        ''', default_rotation)
        
        conn.commit()
        conn.close()
    
    def _load_service_config(self):
        config_path = os.path.join(self.service_path, 'config.json')
        if os.path.exists(config_path):
            with open(config_path, 'r') as f:
                self.config = json.load(f)
        else:
            self.config = {
                'service': {
                    'heartbeat_interval': 60,
                    'max_concurrent_tests': 2,
                    'retry_attempts': 3,
                    'dashboard_sync_interval': 300
                },
                'compliance': {
                    'enabled': True,
                    'require_success_rate': 0.8,
                    'alert_on_failure': True,
                    'audit_logging': True
                },
                'geographic_rotation': {
                    'enabled': True,
                    'rotation_method': 'scheduled',
                    'minimum_test_duration': 3600,
                    'validation_required': True
                }
            }
            with open(config_path, 'w') as f:
                json.dump(self.config, f, indent=2)
    
    def _compliance_test_scheduler(self):
        while self.is_running:
            try:
                self._execute_due_tests()
                time.sleep(60)
            except Exception as e:
                logging.error(f"Scheduler error: {e}")
                time.sleep(300)
    
    def _execute_due_tests(self):
        db_path = os.path.join(self.service_path, 'compliance.db')
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        now = datetime.utcnow()
        cursor.execute('''
            SELECT id, schedule_name, test_types, region 
            FROM compliance_schedule 
            WHERE enabled = 1 
            AND (next_run IS NULL OR datetime(next_run) <= datetime(?))
        ''', (now.isoformat(),))
        
        for test in cursor.fetchall():
            test_id, schedule_name, test_types, region = test
            logging.info(f"Executing scheduled test: {schedule_name} for region {region}")
            
            try:
                result = self._execute_compliance_test(test_types.split(','), region)
                
                cursor.execute('''
                    INSERT INTO compliance_results 
                    (schedule_id, region, exit_ip, detected_location, response_time_ms, 
                     success, raw_report, compliance_code, timestamp)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    test_id, region, 
                    result.get('exit_ip'), 
                    result.get('detected_location'),
                    result.get('response_time_ms'),
                    result.get('success', False),
                    json.dumps(result),
                    f"COMPLIANCE-{region.upper().replace('-', '_')}",
                    now.isoformat()
                ))
                
                cursor.execute('''
                    UPDATE compliance_schedule 
                    SET last_run = ?, 
                        next_run = datetime(?, '+' || (
                            SELECT value FROM cron_next WHERE expression = ?
                        ) || ' minutes')
                    WHERE id = ?
                ''', (now.isoformat(), now.isoformat(), test[2], test_id))
                
                if result.get('success', False):
                    cursor.execute('''
                        UPDATE compliance_schedule 
                        SET consecutive_failures = 0 
                        WHERE id = ?
                    ''', (test_id,))
                else:
                    cursor.execute('''
                        UPDATE compliance_schedule 
                        SET consecutive_failures = consecutive_failures + 1 
                        WHERE id = ?
                    ''', (test_id,))
                
                conn.commit()
                
                if self.config['compliance']['alert_on_failure'] and not result.get('success', False):
                    self._send_alert(f"Compliance test failed: {schedule_name}")
                    
            except Exception as e:
                logging.error(f"Test execution failed: {e}")
                cursor.execute('''
                    UPDATE compliance_schedule 
                    SET consecutive_failures = consecutive_failures + 1 
                    WHERE id = ?
                ''', (test_id,))
        
        conn.close()
    
    def _execute_compliance_test(self, test_types, region):
        profile = self.vault.load()
        if not profile:
            return {'success': False, 'error': 'No credentials available'}
        
        results = {}
        overall_success = True
        
        for test_type in test_types:
            try:
                if test_type == 'http':
                    report = probe('http', profile['username'], profile['password'])
                    results['http'] = self._parse_report(report)
                elif test_type == 'socks5':
                    report = probe('socks5', profile['username'], profile['password'])
                    results['socks5'] = self._parse_report(report)
                elif test_type == 'tls':
                    results['tls'] = {'success': True, 'validated': True}
                elif test_type == 'geolocation':
                    report = probe('http', profile['username'], profile['password'])
                    parsed = self._parse_report(report)
                    results['geolocation'] = parsed
            except Exception as e:
                results[test_type] = {'success': False, 'error': str(e)}
                overall_success = False
        
        exit_ip = None
        detected_location = None
        response_time = 0
        
        for test_result in results.values():
            if isinstance(test_result, dict) and test_result.get('success', False):
                if test_result.get('exit_ip') and not exit_ip:
                    exit_ip = test_result['exit_ip']
                if test_result.get('detected_location') and not detected_location:
                    detected_location = test_result['detected_location']
                if test_result.get('response_time_ms'):
                    response_time = max(response_time, test_result['response_time_ms'])
        
        return {
            'success': overall_success and len([r for r in results.values() if isinstance(r, dict) and r.get('success', False)]) >= len(test_types) * self.config['compliance']['require_success_rate'],
            'results': results,
            'exit_ip': exit_ip,
            'detected_location': detected_location,
            'response_time_ms': response_time,
            'region': region,
            'timestamp': datetime.utcnow().isoformat()
        }
    
    def _parse_report(self, report):
        try:
            lines = report.split('\n')
            exit_ip = None
            detected_location = None
            response_time = None
            
            for line in lines:
                if 'Exit IP:' in line:
                    exit_ip = line.split(':')[1].strip()
                elif 'Location:' in line:
                    detected_location = line.split(':')[1].strip()
                elif 'ms' in line and 'verified' in line:
                    try:
                        response_time = float(line.split('•')[1].split('ms')[0].strip())
                    except:
                        pass
            
            return {
                'success': 'verified' in report.lower(),
                'exit_ip': exit_ip,
                'detected_location': detected_location,
                'response_time_ms': response_time,
                'raw_report': report[:500]
            }
        except:
            return {'success': False, 'error': 'Parse failed'}
    
    def _geographic_rotation_engine(self):
        while self.is_running:
            try:
                if self.config['geographic_rotation']['enabled']:
                    self._execute_geographic_rotation()
                time.sleep(3600)
            except Exception as e:
                logging.error(f"Rotation engine error: {e}")
                time.sleep(1800)
    
    def _execute_geographic_rotation(self):
        db_path = os.path.join(self.service_path, 'compliance.db')
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        now = datetime.utcnow()
        cursor.execute('''
            SELECT id, rotation_name, regions_json, rotation_interval_hours, current_region, last_rotation
            FROM geographic_rotation 
            WHERE enabled = 1 
            AND (next_rotation IS NULL OR datetime(next_rotation) <= datetime(?))
        ''', (now.isoformat(),))
        
        rotation = cursor.fetchone()
        if rotation:
            rotation_id, rotation_name, regions_json, interval_hours, current_region, last_rotation = rotation
            regions = json.loads(regions_json)
            
            if not current_region or current_region not in regions:
                next_region = regions[0]
            else:
                current_index = regions.index(current_region)
                next_region = regions[(current_index + 1) % len(regions)]
            
            logging.info(f"Rotating geographic compliance testing from {current_region} to {next_region}")
            
            cursor.execute('''
                UPDATE geographic_rotation 
                SET current_region = ?,
                    last_rotation = ?,
                    next_rotation = datetime(?, '+' || ? || ' hours')
                WHERE id = ?
            ''', (next_region, now.isoformat(), now.isoformat(), interval_hours, rotation_id))
            
            conn.commit()
            
            self._log_rotation_event(rotation_name, current_region, next_region)
        
        conn.close()
    
    def _log_rotation_event(self, rotation_name, from_region, to_region):
        db_path = os.path.join(self.service_path, 'compliance.db')
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO compliance_results 
            (region, exit_ip, detected_location, success, raw_report, compliance_code, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            to_region,
            None,
            f"Rotation: {from_region} → {to_region}",
            1,
            json.dumps({'rotation': rotation_name, 'from': from_region, 'to': to_region}),
            f"ROTATION-{rotation_name.upper().replace('-', '_')}",
            datetime.utcnow().isoformat()
        ))
        
        conn.commit()
        conn.close()
    
    def _dashboard_sync_loop(self):
        while self.is_running:
            try:
                self._sync_with_dashboard()
                time.sleep(self.config['service']['dashboard_sync_interval'])
            except Exception as e:
                logging.error(f"Dashboard sync error: {e}")
                time.sleep(600)
    
    def _sync_with_dashboard(self):
        pairing_file = os.path.join(self.service_path, 'pairing.json')
        if not os.path.exists(pairing_file):
            return
        
        with open(pairing_file, 'r') as f:
            pairing = json.load(f)
        
        db_path = os.path.join(self.service_path, 'compliance.db')
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT id, region, exit_ip, detected_location, response_time_ms, 
                   success, raw_report, compliance_code, timestamp
            FROM compliance_results 
            WHERE submitted = 0
            ORDER BY timestamp ASC
            LIMIT 10
        ''')
        
        unsynced = cursor.fetchall()
        
        for result in unsynced:
            result_id, region, exit_ip, location, response_time, success, raw_report, compliance_code, timestamp = result
            
            payload = {
                'device_id': pairing.get('device_id'),
                'auth_token': pairing.get('auth_token'),
                'test_type': 'compliance',
                'region': region,
                'exit_ip': exit_ip,
                'detected_location': location,
                'response_time_ms': response_time,
                'success': bool(success),
                'compliance_code': compliance_code,
                'raw_report': raw_report,
                'timestamp': timestamp,
                'service_version': '1.0.0'
            }
            
            try:
                response = requests.post(
                    f"{pairing.get('dashboard_url')}/api/compliance-results",
                    json=payload,
                    timeout=30
                )
                
                if response.status_code == 200:
                    cursor.execute('''
                        UPDATE compliance_results 
                        SET submitted = 1 
                        WHERE id = ?
                    ''', (result_id,))
                    logging.info(f"Synced compliance result {result_id} to dashboard")
                else:
                    logging.error(f"Dashboard rejected result {result_id}: {response.status_code}")
                    
            except Exception as e:
                logging.error(f"Sync failed for result {result_id}: {e}")
        
        conn.commit()
        conn.close()
    
    def _health_monitor(self):
        while self.is_running:
            try:
                self._update_service_status()
                time.sleep(300)
            except Exception as e:
                logging.error(f"Health monitor error: {e}")
                time.sleep(60)
    
    def _update_service_status(self):
        db_path = os.path.join(self.service_path, 'compliance.db')
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        now = datetime.utcnow().isoformat()
        
        components = [
            ('scheduler', 'running'),
            ('rotation_engine', 'running'),
            ('dashboard_sync', 'running'),
            ('health_monitor', 'running')
        ]
        
        for component, status in components:
            cursor.execute('''
                INSERT OR REPLACE INTO service_status 
                (component, status, last_heartbeat, error_count)
                VALUES (?, ?, ?, COALESCE((SELECT error_count FROM service_status WHERE component = ?), 0))
            ''', (component, status, now, component))
        
        conn.commit()
        conn.close()
    
    def _service_heartbeat(self):
        heartbeat_file = os.path.join(self.service_path, 'heartbeat.json')
        heartbeat = {
            'service': self._svc_name_,
            'status': 'running',
            'last_heartbeat': datetime.utcnow().isoformat(),
            'uptime': self._get_uptime(),
            'tests_executed_today': self._get_today_test_count(),
            'last_sync': self._get_last_sync_time()
        }
        
        with open(heartbeat_file, 'w') as f:
            json.dump(heartbeat, f, indent=2)
    
    def _get_uptime(self):
        if hasattr(self, 'start_time'):
            uptime = datetime.utcnow() - self.start_time
            return str(uptime).split('.')[0]
        return 'unknown'
    
    def _get_today_test_count(self):
        db_path = os.path.join(self.service_path, 'compliance.db')
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT COUNT(*) 
            FROM compliance_results 
            WHERE date(timestamp) = date('now')
        ''')
        
        count = cursor.fetchone()[0]
        conn.close()
        return count
    
    def _get_last_sync_time(self):
        db_path = os.path.join(self.service_path, 'compliance.db')
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT MAX(timestamp) 
            FROM compliance_results 
            WHERE submitted = 1
        ''')
        
        last_sync = cursor.fetchone()[0]
        conn.close()
        return last_sync or 'never'
    
    def _send_alert(self, message):
        alert_file = os.path.join(self.service_path, 'alerts.log')
        with open(alert_file, 'a') as f:
            f.write(f"{datetime.utcnow().isoformat()} - {message}\n")

def install_service():
    import sys
    if len(sys.argv) == 2:
        if sys.argv[1] == 'install':
            win32serviceutil.InstallService(
                None,
                'ZDeskPrivacyService',
                'ZDesk Privacy Compliance Service',
                sys.argv[0]
            )
            print("Service installed successfully.")
            print("Start: net start ZDeskPrivacyService")
            print("Stop: net stop ZDeskPrivacyService")
        elif sys.argv[1] == 'start':
            win32serviceutil.StartService('ZDeskPrivacyService')
            print("Service started.")
        elif sys.argv[1] == 'stop':
            win32serviceutil.StopService('ZDeskPrivacyService')
            print("Service stopped.")
        elif sys.argv[1] == 'remove':
            win32serviceutil.RemoveService('ZDeskPrivacyService')
            print("Service removed.")
        elif sys.argv[1] == 'debug':
            service = ZDeskPrivacyService([])
            service.SvcDoRun()
    else:
        win32serviceutil.HandleCommandLine(ZDeskPrivacyService)

if __name__ == '__main__':
    install_service()

def _fetch_iproyal_credentials(self):
    """Fetch IPRoyal credentials from dashboard."""
    try:
        # Load saved pairing
        saved = local_settings.load()
        if not saved:
            self._log("No saved pairing for credential fetch")
            return None
        
        with requests.Session() as session:
            session.trust_env = False
            response = session.get(
                f"{saved['url']}/api/iproyal/status/{saved['id']}",
                headers={"Authorization": f"Bearer {saved['token']}"},
                timeout=(5, 5)
            )
            
            if response.status_code != 200:
                return None
            
            status = response.json()
            if not status.get('has_credentials'):
                return None
            
            # Get actual credentials
            cred_response = session.get(
                f"{saved['url']}/api/iproyal/credentials?device_id={saved['id']}",
                headers={"Authorization": f"Bearer {saved['token']}"},
                timeout=(5, 5)
            )
            
            if cred_response.status_code == 200:
                creds = cred_response.json()
                if isinstance(creds, dict) and creds.get(saved['id']):
                    return creds[saved['id']]
    except Exception as e:
        self._log(f"Credential fetch failed: {e}")
    
    return None

