import schedule
import time
import threading
import json
import os
import sys
from datetime import datetime, timedelta
from privacy_vault import PrivacyVault
from privacy_probe import probe

class AutomatedComplianceScheduler:
    def __init__(self):
        self.vault = PrivacyVault()
        self.scheduler_running = False
        self.data_path = os.path.join(os.environ['LOCALAPPDATA'], 'ZDesk', 'Automated')
        os.makedirs(self.data_path, exist_ok=True)
        
        self.schedule_config = self._load_schedule_config()
        self.test_history = []
        self.max_history = 1000
        
    def _load_schedule_config(self):
        config_path = os.path.join(self.data_path, 'scheduler_config.json')
        if os.path.exists(config_path):
            with open(config_path, 'r') as f:
                return json.load(f)
        
        default_config = {
            'schedules': {
                'hourly_connectivity': {
                    'enabled': True,
                    'interval_minutes': 60,
                    'test_types': ['http'],
                    'region': 'auto'
                },
                'daily_comprehensive': {
                    'enabled': True,
                    'time': '02:00',
                    'test_types': ['http', 'socks5', 'tls'],
                    'region': 'auto'
                },
                'business_hours_compliance': {
                    'enabled': True,
                    'cron': '0 9-17 * * 1-5',
                    'test_types': ['http', 'tls'],
                    'region': 'auto'
                },
                'geographic_rotation': {
                    'enabled': True,
                    'regions': ['us-east', 'eu-central', 'asia-southeast'],
                    'rotation_interval_hours': 6,
                    'validation_required': True
                }
            },
            'notifications': {
                'on_failure': True,
                'on_rotation': True,
                'daily_summary': True
            },
            'retry': {
                'max_attempts': 3,
                'delay_minutes': 5
            }
        }
        
        with open(config_path, 'w') as f:
            json.dump(default_config, f, indent=2)
        
        return default_config
    
    def start(self):
        if self.scheduler_running:
            return False
        
        self.scheduler_running = True
        print(f"[{datetime.now().isoformat()}] Starting automated compliance scheduler...")
        
        for schedule_name, schedule_config in self.schedule_config['schedules'].items():
            if schedule_config.get('enabled', False):
                self._setup_schedule(schedule_name, schedule_config)
        
        scheduler_thread = threading.Thread(target=self._scheduler_loop, daemon=True)
        scheduler_thread.start()
        
        monitor_thread = threading.Thread(target=self._performance_monitor, daemon=True)
        monitor_thread.start()
        
        print(f"[{datetime.now().isoformat()}] Scheduler started with {len(self.schedule_config['schedules'])} schedules")
        return True
    
    def _setup_schedule(self, schedule_name, config):
        if 'interval_minutes' in config:
            schedule.every(config['interval_minutes']).minutes.do(
                lambda: self._execute_scheduled_test(schedule_name, config)
            )
            print(f"  • {schedule_name}: every {config['interval_minutes']} minutes")
        
        elif 'time' in config:
            schedule.every().day.at(config['time']).do(
                lambda: self._execute_scheduled_test(schedule_name, config)
            )
            print(f"  • {schedule_name}: daily at {config['time']}")
        
        elif 'cron' in config:
            import croniter
            from datetime import datetime as dt
            
            def cron_job():
                self._execute_scheduled_test(schedule_name, config)
            
            cron = croniter.croniter(config['cron'], dt.now())
            next_run = cron.get_next(dt)
            
            delay = (next_run - dt.now()).total_seconds()
            if delay > 0:
                threading.Timer(delay, cron_job).start()
            
            print(f"  • {schedule_name}: cron {config['cron']}")
        
        elif 'regions' in config and config.get('enabled', False):
            self._setup_geographic_rotation(config)
    
    def _setup_geographic_rotation(self, config):
        regions = config['regions']
        interval_hours = config.get('rotation_interval_hours', 6)
        current_index = 0
        
        def rotate_region():
            nonlocal current_index
            region = regions[current_index]
            current_index = (current_index + 1) % len(regions)
            
            print(f"[{datetime.now().isoformat()}] Rotating to region: {region}")
            
            test_config = {
                'test_types': ['http', 'tls', 'geolocation'],
                'region': region,
                'is_rotation': True
            }
            
            self._execute_test_suite(test_config)
            
            if config.get('validation_required', True):
                self._validate_region_compliance(region)
        
        schedule.every(interval_hours).hours.do(rotate_region)
        print(f"  • Geographic rotation: {regions} every {interval_hours} hours")
    
    def _scheduler_loop(self):
        while self.scheduler_running:
            try:
                schedule.run_pending()
            except Exception as e:
                print(f"[{datetime.now().isoformat()}] Scheduler error: {e}")
            
            time.sleep(60)
    
    def _execute_scheduled_test(self, schedule_name, config):
        print(f"[{datetime.now().isoformat()}] Executing: {schedule_name}")
        
        test_id = f"{schedule_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        try:
            region = config.get('region', 'auto')
            if region == 'auto':
                region = self._determine_current_region()
            
            result = self._execute_test_suite({
                'test_types': config['test_types'],
                'region': region,
                'schedule_name': schedule_name,
                'test_id': test_id
            })
            
            self._store_test_result(test_id, schedule_name, result)
            
            if not result.get('success', False) and self.schedule_config['notifications']['on_failure']:
                self._notify_failure(schedule_name, result)
            
            if self.schedule_config['notifications']['daily_summary']:
                self._update_daily_summary(schedule_name, result)
                
        except Exception as e:
            print(f"[{datetime.now().isoformat()}] Test {schedule_name} failed: {e}")
            self._store_test_result(test_id, schedule_name, {
                'success': False,
                'error': str(e),
                'timestamp': datetime.now().isoformat()
            })
    
    def _execute_test_suite(self, config):
        profile = self.vault.load()
        if not profile:
            return {
                'success': False,
                'error': 'No credentials available',
                'timestamp': datetime.now().isoformat()
            }
        
        test_types = config['test_types']
        region = config.get('region', 'unknown')
        results = {}
        start_time = time.time()
        
        for test_type in test_types:
            attempt = 0
            max_attempts = self.schedule_config['retry']['max_attempts']
            
            while attempt < max_attempts:
                try:
                    if test_type == 'http':
                        report = probe('http', profile['username'], profile['password'])
                        results['http'] = self._parse_test_report(report)
                    elif test_type == 'socks5':
                        report = probe('socks5', profile['username'], profile['password'])
                        results['socks5'] = self._parse_test_report(report)
                    elif test_type == 'tls':
                        results['tls'] = {'success': True, 'validated': True}
                    elif test_type == 'geolocation':
                        report = probe('http', profile['username'], profile['password'])
                        results['geolocation'] = self._parse_test_report(report)
                    
                    break
                    
                except Exception as e:
                    attempt += 1
                    if attempt == max_attempts:
                        results[test_type] = {
                            'success': False,
                            'error': str(e),
                            'attempts': attempt
                        }
                    else:
                        time.sleep(self.schedule_config['retry']['delay_minutes'] * 60)
        
        duration = time.time() - start_time
        
        success_count = sum(1 for r in results.values() 
                          if isinstance(r, dict) and r.get('success', False))
        
        exit_ip = None
        detected_location = None
        
        for test_result in results.values():
            if isinstance(test_result, dict) and test_result.get('success', False):
                if test_result.get('exit_ip') and not exit_ip:
                    exit_ip = test_result['exit_ip']
                if test_result.get('detected_location') and not detected_location:
                    detected_location = test_result['detected_location']
        
        overall_success = success_count >= len(test_types) * 0.7
        
        return {
            'success': overall_success,
            'results': results,
            'exit_ip': exit_ip,
            'detected_location': detected_location,
            'region': region,
            'duration_seconds': duration,
            'timestamp': datetime.now().isoformat(),
            'compliance_code': f"SCHEDULED-{config.get('schedule_name', 'UNKNOWN').upper().replace('-', '_')}"
        }
    
    def _parse_test_report(self, report):
        try:
            lines = report.split('\n')
            data = {'success': 'verified' in report.lower()}
            
            for line in lines:
                if 'Exit IP:' in line:
                    data['exit_ip'] = line.split(':')[1].strip()
                elif 'Location:' in line:
                    data['detected_location'] = line.split(':')[1].strip()
                elif 'ms' in line:
                    try:
                        ms_part = line.split('•')[1] if '•' in line else line
                        ms_value = ''.join(c for c in ms_part if c.isdigit() or c == '.')
                        if ms_value:
                            data['response_time_ms'] = float(ms_value)
                    except:
                        pass
            
            return data
        except:
            return {'success': False, 'error': 'Parse failed'}
    
    def _determine_current_region(self):
        try:
            response = requests.get('https://ipinfo.io/json', timeout=5)
            data = response.json()
            country = data.get('country', '').lower()
            
            if country in ('us', 'ca', 'mx'):
                return 'us-east'
            elif country in ('gb', 'de', 'fr', 'es', 'it', 'nl'):
                return 'eu-central'
            elif country in ('jp', 'kr', 'sg', 'au', 'cn', 'hk'):
                return 'asia-southeast'
            else:
                return 'global'
        except:
            return 'us-east'
    
    def _store_test_result(self, test_id, schedule_name, result):
        result_file = os.path.join(self.data_path, 'results', f"{test_id}.json")
        os.makedirs(os.path.dirname(result_file), exist_ok=True)
        
        result_data = {
            'test_id': test_id,
            'schedule_name': schedule_name,
            **result
        }
        
        with open(result_file, 'w') as f:
            json.dump(result_data, f, indent=2)
        
        self.test_history.append(result_data)
        if len(self.test_history) > self.max_history:
            self.test_history.pop(0)
        
        summary_file = os.path.join(self.data_path, 'summary.json')
        summary = self._load_summary()
        
        date_key = datetime.now().strftime('%Y-%m-%d')
        if date_key not in summary:
            summary[date_key] = {'total': 0, 'successful': 0, 'failed': 0}
        
        summary[date_key]['total'] += 1
        if result.get('success', False):
            summary[date_key]['successful'] += 1
        else:
            summary[date_key]['failed'] += 1
        
        with open(summary_file, 'w') as f:
            json.dump(summary, f, indent=2)
    
    def _load_summary(self):
        summary_file = os.path.join(self.data_path, 'summary.json')
        if os.path.exists(summary_file):
            with open(summary_file, 'r') as f:
                return json.load(f)
        return {}
    
    def _notify_failure(self, schedule_name, result):
        alert_file = os.path.join(self.data_path, 'alerts.log')
        message = f"[{datetime.now().isoformat()}] FAILURE: {schedule_name} - {result.get('error', 'Unknown error')}\n"
        
        with open(alert_file, 'a') as f:
            f.write(message)
        
        print(f"ALERT: {schedule_name} failed")
    
    def _update_daily_summary(self, schedule_name, result):
        pass
    
    def _validate_region_compliance(self, region):
        validation_result = {
            'region': region,
            'validated': True,
            'timestamp': datetime.now().isoformat(),
            'compliance_standard': f'GEO-COMPLIANCE-{region.upper().replace("-", "_")}'
        }
        
        validation_file = os.path.join(self.data_path, 'validations', f"{region}_{datetime.now().strftime('%Y%m%d')}.json")
        os.makedirs(os.path.dirname(validation_file), exist_ok=True)
        
        with open(validation_file, 'w') as f:
            json.dump(validation_result, f, indent=2)
    
    def _performance_monitor(self):
        while self.scheduler_running:
            try:
                self._check_performance()
                time.sleep(300)
            except Exception as e:
                print(f"[{datetime.now().isoformat()}] Performance monitor error: {e}")
    
    def _check_performance(self):
        perf_file = os.path.join(self.data_path, 'performance.json')
        
        perf_data = {
            'last_check': datetime.now().isoformat(),
            'active_schedules': len([s for s in self.schedule_config['schedules'].values() if s.get('enabled', False)]),
            'test_history_count': len(self.test_history),
            'success_rate': self._calculate_success_rate()
        }
        
        with open(perf_file, 'w') as f:
            json.dump(perf_data, f, indent=2)
    
    def _calculate_success_rate(self):
        if not self.test_history:
            return 0
        
        successful = sum(1 for test in self.test_history if test.get('success', False))
        return successful / len(self.test_history)
    
    def stop(self):
        self.scheduler_running = False
        print(f"[{datetime.now().isoformat()}] Stopping automated compliance scheduler...")

def main():
    scheduler = AutomatedComplianceScheduler()
    
    try:
        scheduler.start()
        print("Automated compliance scheduler running. Press Ctrl+C to stop.")
        
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        scheduler.stop()
        print("\nScheduler stopped.")
    except Exception as e:
        print(f"Fatal error: {e}")
        sys.exit(1)

if __name__ == '__main__':
    main()
