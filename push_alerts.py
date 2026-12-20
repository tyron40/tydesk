"""Opt-in Android text notifications only. No device control or capture."""
import os, re, threading, time
from datetime import timedelta
import device_registry

PROJECT = 'screen-viewer-d7a4b'
PACKAGE = 'com.zdesk.companion'
TOKEN = re.compile(r'[A-Za-z0-9:_.-]{20,2048}\Z')
configured = bool(os.environ.get('GOOGLE_APPLICATION_CREDENTIALS'))
_app = None
_app_lock = threading.Lock()

def firebase():
    global _app
    with _app_lock:
        if _app is None:
            import firebase_admin
            _app = firebase_admin.initialize_app(
                options={'projectId': PROJECT, 'httpTimeout': 10},
                name='zdesk-notifications')
        return _app

def check_credentials():
    """Validate the live FCM API and service account without delivering a message."""
    if not configured:
        return
    try:
        from firebase_admin import messaging
        messaging.send(messaging.Message(topic='zdesk-validation-only',
            data={'kind':'credential_check'}), dry_run=True, app=firebase())
        print('ZDesk FCM: authentication and validation passed (no notification sent)', flush=True)
    except Exception as exc:
        # Never log credentials, registration tokens or remote error bodies.
        print('ZDesk FCM: validation failed (' + type(exc).__name__ + ')', flush=True)

def send(registrations, title, message):
    """Send only visible text, with bounded expiry. Return accepted/invalid/failed."""
    if not registrations:
        return {}, []
    from firebase_admin import messaging
    messages = [messaging.Message(token=token,
                data={'kind':'zdesk_text_alert','title':title,'message':message,'device_id':identity},
                android=messaging.AndroidConfig(priority='high', ttl=timedelta(minutes=5),
                    restricted_package_name=PACKAGE)) for identity,token in registrations]
    response = messaging.send_each(messages, app=firebase())
    states, invalid = {}, []
    for (identity,token), result in zip(registrations,response.responses):
        if result.success:
            states[identity] = 'accepted'
        else:
            states[identity] = 'failed'
            if isinstance(result.exception, messaging.UnregisteredError):
                invalid.append((identity,token))
    return states, invalid

class Registrations:
    """Private service-role storage when enabled; SQLite otherwise."""
    def __init__(self, db, lock):
        self.db, self.lock = db, lock
        self.cache, self.expires = {}, 0
        with lock:
            db.execute('CREATE TABLE IF NOT EXISTS push_registrations (id TEXT PRIMARY KEY, registration_token TEXT NOT NULL)')
            db.commit()

    def list(self, fresh=False):
        if not configured: return {}
        with self.lock:
            if not fresh and self.expires > time.monotonic():
                return dict(self.cache)
            if device_registry.ENABLED:
                rows = device_registry.call('push_list')
                result = {row['id']: row['registration_token'] for row in rows}
            else:
                result = dict(self.db.execute('SELECT id,registration_token FROM push_registrations'))
            self.cache, self.expires = result, time.monotonic()+15
            return dict(result)

    def update(self, identity, token=None, expected=None):
        with self.lock:
            if device_registry.ENABLED:
                if token is not None:
                    device_registry.call('push_register', id=identity, registration_token=token)
                else:
                    args = {'id':identity}
                    if expected is not None: args['registration_token'] = expected
                    device_registry.call('push_delete', **args)
            elif token is not None:
                self.db.execute('INSERT OR REPLACE INTO push_registrations VALUES (?,?)',(identity,token))
            elif expected is None:
                self.db.execute('DELETE FROM push_registrations WHERE id=?',(identity,))
            else:
                self.db.execute('DELETE FROM push_registrations WHERE id=? AND registration_token=?',(identity,expected))
            self.db.commit()
            self.expires = 0

    def revoked(self, identity):
        # Durable storage cascades on revoke; avoid making a second network call.
        with self.lock:
            self.db.execute('DELETE FROM push_registrations WHERE id=?',(identity,))
            self.db.commit()
            self.expires = 0
