"""ZDesk v2: persistent single-owner remote desktop broker."""
import os, secrets, time, threading, math, sqlite3, hashlib
import device_registry
import push_alerts
import connection_access
import remote_input
from pathlib import Path
from collections import deque
from functools import wraps
from flask import Flask, request, jsonify, abort, render_template, Response, redirect
app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 21 * 1024 * 1024
ADMIN = os.environ.get('TYDESK_PASSWORD', '')
if len(ADMIN) < 16:
    raise RuntimeError('Set TYDESK_PASSWORD to a unique password of at least 16 characters.')
lock = threading.RLock()
frame_ready = threading.Condition(lock)
commands_ready = threading.Condition(lock)
DATA = Path(os.environ.get('TYDESK_DATA', './data')).resolve()
DATA.mkdir(parents=True, exist_ok=True)
db = sqlite3.connect(DATA / 'tydesk.db', check_same_thread=False)
db.execute('CREATE TABLE IF NOT EXISTS devices (id TEXT PRIMARY KEY, token TEXT, name TEXT)')
db.execute('CREATE TABLE IF NOT EXISTS audit (time REAL, device TEXT, event TEXT)')
db.commit()
push_registrations = push_alerts.Registrations(db, lock)
def audit(identity, event):
    db.execute('INSERT INTO audit VALUES (?,?,?)', (time.time(), identity, event))
    db.commit()
def fresh(token, name):
    return dict(token=token, name=name, seen=0, frame=b'', frame_seq=0, commands=deque(maxlen=50), control=False,
        camera=False, camera_frame=b'', camera_seen=0, audio=False, files=False, audio_chunks=deque(maxlen=32), audio_seq=0, audio_stream=secrets.token_hex(8), share=[], protocol=1, cursor='default', audio_status={'state':'waiting','message':'Waiting for system audio'})
if device_registry.ENABLED:
    # Durable registry is authoritative. Never resurrect locally cached revocations.
    rows=device_registry.list_devices()
    db.execute('DELETE FROM devices')
    db.executemany('INSERT INTO devices VALUES (?,?,?)',[(d['id'],d['token'],d['name']) for d in rows]);db.commit()
devices = {identity: fresh(token,name) for identity,token,name in db.execute('SELECT * FROM devices')}

db.execute('CREATE TABLE IF NOT EXISTS connection_settings (id TEXT PRIMARY KEY, passcode_hash TEXT)')
if device_registry.ENABLED:
    passcode_hash=device_registry.get_passcode()
    db.execute("INSERT OR REPLACE INTO connection_settings VALUES ('primary',?)",(passcode_hash,));db.commit()
else:
    row=db.execute("SELECT passcode_hash FROM connection_settings WHERE id='primary'").fetchone()
    passcode_hash=row[0] if row else None
enrollment_gate=connection_access.EnrollmentGate()
pairings = {}
failed_auth = {}

def admin(fn):
    @wraps(fn)
    def wrapped(*a, **kw):
        supplied = request.headers.get('Authorization', '').removeprefix('Bearer ')
        # Successful authentication must not be locked out by unrelated invalid
        # requests sharing a reverse-proxy address. Never reset the failure
        # budget on success: invalid requests remain throttled independently.
        if secrets.compare_digest(supplied.encode('utf-8'), ADMIN.encode('utf-8')):
            return fn(*a, **kw)
        with lock:
            now = time.monotonic(); peer = request.remote_addr or 'unknown'
            if len(failed_auth)>1000: failed_auth.clear()
            failures = failed_auth.setdefault(peer, deque(maxlen=20))
            while failures and now-failures[0]>60: failures.popleft()
            if len(failures)>=20:
                response=jsonify(error='Too many incorrect password attempts. Try again shortly.')
                response.status_code=429
                response.headers['Retry-After']=str(max(1,math.ceil(60-(now-failures[0]))))
                return response
            failures.append(now)
            abort(401)
    return wrapped

def device(identity):
    d = devices.get(identity)
    supplied = request.headers.get('Authorization', '').removeprefix('Bearer ')
    if not d or not secrets.compare_digest(hashlib.sha256(supplied.encode()).hexdigest(), d['token']): abort(401)
    return d

@app.after_request
def headers(response):
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' blob:; media-src 'self' blob:; frame-ancestors 'none'"
    return response

@app.before_request
def canonical_browser_address():
    # Only browser page navigations move addresses. Native API traffic stays on
    # the original broker, and the gateway does not forward Sec-Fetch headers.
    if (request.method in ('GET', 'HEAD') and request.host.split(':')[0] == 'tydesk-broker.onrender.com'
            and request.path in ('/', '/companion')
            and request.headers.get('Sec-Fetch-Mode') == 'navigate'):
        from urllib.parse import urlencode
        target = 'https://zdesk-nnym.onrender.com' + request.path
        if request.args:
            target += '?' + urlencode(list(request.args.items(multi=True)))
        return redirect(target, code=302)

@app.get('/')
def index(): return render_template('index.html',durable_devices=device_registry.ENABLED)

from browser_routes import install as install_browser
install_browser(app)

@app.post('/api/pairing')
@admin
def pairing():
    with lock:
        now = time.time()
        for key in list(pairings):
            if pairings[key] < now: del pairings[key]
        if len(pairings)>=100: abort(429)
        code = secrets.token_urlsafe(18)
        pairings[code] = now + 300
    return jsonify(code=code, expires_in=300)

@app.route('/api/access-passcode',methods=['GET','PUT','DELETE'])
@admin
def access_passcode():
    global passcode_hash
    with lock:
        if request.method=='GET':return jsonify(enabled=bool(passcode_hash),minimum_length=16)
        encoded=None
        if request.method=='PUT':
            data=request.get_json(silent=True)
            try:encoded=connection_access.encode(data.get('passcode') if isinstance(data,dict) else None)
            except ValueError as e:abort(400,description=str(e))
        try:device_registry.set_passcode(encoded)
        except Exception:abort(503,description='Could not save connection settings. Try again shortly.')
        db.execute("INSERT OR REPLACE INTO connection_settings VALUES ('primary',?)",(encoded,));db.commit()
        passcode_hash=encoded
        audit('dashboard','connection passcode changed' if encoded else 'connection passcode disabled')
        return jsonify(enabled=bool(encoded),minimum_length=16)

@app.post('/api/enroll')
def enroll():
    data = request.get_json()
    if not isinstance(data,dict): abort(400)
    if not enrollment_gate.permit(request.remote_addr or 'unknown'):abort(429)
    with lock:
        if len(devices)>=100: abort(429)
        code=data.get('code','')
        if not isinstance(code,str) or not 1<=len(code)<=200:abort(403)
        expires = pairings.pop(code, 0)
        if expires < time.time() and not connection_access.verify(code,passcode_hash): abort(403)
        identity, token = secrets.token_hex(12), secrets.token_urlsafe(32)
        name = str(data.get('name', 'Windows PC'))[:80] or 'Computer'
        digest = hashlib.sha256(token.encode()).hexdigest()
        try:device_registry.register(identity,digest,name)
        except Exception:abort(503,description='Saved-device registry is temporarily unavailable. Try pairing again shortly.')
        devices[identity] = fresh(digest, name)
        db.execute('INSERT INTO devices VALUES (?,?,?)', (identity,digest,name)); db.commit()
        audit(identity, 'enrolled')
    return jsonify(id=identity, token=token)

def display_wake_ready(d, now):
    return bool(d.get('wake_session') and now-d['seen'] < 8)

@app.get('/api/devices')
@admin
def listing():
    try: push_ids = set(push_registrations.list())
    except Exception: push_ids = set()
    with lock:
        return jsonify([dict(id=k, name=d['name'], online=time.time()-d['seen'] < 20,
            camera=d.get('camera',False), control=d['control'], audio=d['audio'], files=d['files'], protocol=d['protocol'],
            wake_ready=display_wake_ready(d, time.time()),
            platform='android' if k in push_ids else d.get('platform','unknown'), push_ready=k in push_ids, alerts_ready=k in push_ids or time.time()-d.get('alert_ready',0)<12, removal_supported=d.get('removal_supported',False),
            removal_state=('expired' if d.get('removal',{}).get('state') in ('pending','confirmation_required') and time.time()>d['removal']['expires']+(120 if d['removal']['state']=='confirmation_required' else 0) else d.get('removal',{}).get('state'))) for k,d in devices.items()])

@app.post('/api/devices/<identity>/frame')
def frame_upload(identity):
    with lock:
        d = device(identity)
        if request.mimetype != 'image/jpeg': abort(415)
        payload = request.get_data()
        if len(payload)>3*1024*1024: abort(413)
        d['frame'] = payload
        d['frame_seq'] = d.get('frame_seq', 0) + 1
        d['seen'] = time.time()
        frame_ready.notify_all()
        d['protocol']=2 if request.headers.get('X-TyDesk-Protocol')=='2' else 1
        cursor=request.headers.get('X-Remote-Cursor','default');d['cursor']=cursor if cursor in remote_input.CURSORS else 'default'
        d['control'] = request.headers.get('X-Allow-Control') == 'yes'
        platform=request.headers.get('X-Companion-Platform','unknown')
        d['platform']=platform if platform in ('windows','android','macos','linux','ios') else 'unknown'
        wake_session = request.headers.get('X-Display-Wake-Session', '')
        if d['platform'] != 'android' or len(wake_session) != 32 or any(c not in '0123456789abcdef' for c in wake_session):
            wake_session = ''
        if d.get('wake_session') != wake_session:
            d.pop('wake_request', None)
            d['wake_session'] = wake_session
        d['removal_supported']=d['platform'] in ('windows','android') and request.headers.get('X-Companion-Removal')=='1'
        d['camera'] = request.headers.get('X-Allow-Camera') == 'yes'
        if not d['camera']:d['camera_frame']=b'';d['camera_seen']=0
        d['audio'] = request.headers.get('X-Allow-Audio') == 'yes'
        d['files'] = request.headers.get('X-Allow-Files') == 'yes'
        if not d['audio']: d['audio_chunks'].clear()
        if not d['control']: d['commands'].clear()
    return '', 204

@app.get('/api/devices/<identity>/frame')
@admin
def frame_download(identity):
    # Wait for the NEXT image instead of repeatedly downloading the same JPEG.
    # The legacy no-query route remains compatible with existing clients.
    since = request.args.get('since', default=-1, type=int)
    wait = max(0., min(request.args.get('wait', default=0., type=float) or 0., 5.))
    with frame_ready:
        d = devices.get(identity)
        if not d: abort(404)
        if wait and since == d.get('frame_seq', 0):
            frame_ready.wait_for(lambda: devices.get(identity) is not d or
                d.get('frame_seq', 0) != since or time.time()-d['seen'] >= 20,
                timeout=wait)
        if devices.get(identity) is not d or time.time()-d['seen'] >= 20 or not d['frame']: abort(404)
        wake_ready = display_wake_ready(d, time.time())
        headers = {'X-Display-Wake-Ready': 'yes' if wake_ready else 'no',
                   'X-Control-Ready': 'yes' if d['control'] else 'no'}
        if since == d.get('frame_seq', 0):
            return '', 204, headers
        headers.update({'X-Remote-Cursor': d['cursor'], 'X-Frame-Seq': str(d.get('frame_seq', 0))})
        return Response(d['frame'], mimetype='image/jpeg',
            headers=headers)

# Text-only notices, separate from remote input and power controls.
@app.route('/api/devices/<identity>/push-registration', methods=['PUT','DELETE'])
def push_registration(identity):
    if not push_alerts.configured: abort(503, description='Push notifications are not configured on this server.')
    with lock:
        device(identity)
        data = request.get_json(silent=True)
        token = data.get('token') if isinstance(data,dict) else None
        if request.method == 'PUT' and (not isinstance(token,str) or not push_alerts.TOKEN.fullmatch(token)):
            abort(400)
        try: push_registrations.update(identity, token if request.method == 'PUT' else None)
        except Exception: abort(503, description='Notification registration storage temporarily unavailable.')
        audit(identity, 'phone alerts enabled' if request.method == 'PUT' else 'phone alerts disabled')
    return '', 204

@app.post('/api/alerts')
@admin
def send_alert():
    data = request.get_json(silent=True)
    if not isinstance(data, dict): abort(400)
    title, message, targets = data.get('title'), data.get('message'), data.get('targets')
    if not isinstance(title,str) or not 1<=len(title.strip())<=80 or not isinstance(message,str) or not 1<=len(message.strip())<=240: abort(400)
    if not isinstance(targets,list) or not 1<=len(targets)<=100 or any(not isinstance(i,str) for i in targets): abort(400)
    now=time.time()
    queued=0
    registrations=[]
    try: push_tokens=push_registrations.list(fresh=True)
    except Exception: abort(503,description='Notification registration storage temporarily unavailable.')
    targets=set(targets)
    with lock:
        seen_tokens=set()
        for identity in targets:
            d=devices.get(identity)
            if not d or now-d.get('alert_sent',0)<30: continue
            token=push_tokens.get(identity)
            if token:
                if token in seen_tokens: continue
                seen_tokens.add(token)
                d['alert_sent']=now
                registrations.append((identity,token))
            elif now-d.get('alert_ready',0)<=12:
                d['alert_sent']=now
                d['alert_pending']={'title':title.strip(),'message':message.strip(),'expires':now+10}
                queued+=1
                audit(identity,'text alert queued')
    accepted=failed=0
    if registrations:
        try:
            states, invalid=push_alerts.send(registrations,title.strip(),message.strip())
            accepted=sum(v=='accepted' for v in states.values())
            failed=len(registrations)-accepted
            with lock:
                for identity,state in states.items():
                    audit(identity, 'FCM accepted text alert' if state=='accepted' else 'FCM text alert failed')
                for identity,token in invalid:
                    try:push_registrations.update(identity,expected=token)
                    except Exception:pass
        except Exception as exc:
            failed=len(registrations)
            print('ZDesk FCM: send failed ('+type(exc).__name__+')',flush=True)
    return jsonify(queued=queued, accepted=accepted, failed=failed, requested=len(targets))

@app.get('/api/devices/<identity>/alerts')
def receive_alert(identity):
    with lock:
        d=device(identity)
        d['alert_ready']=time.time()
        item=d.pop('alert_pending',None)
        if item and item['expires']>=time.time():
            return jsonify(title=item['title'],message=item['message'])
        return jsonify(None)

@app.post('/api/devices/<identity>/wake')
@admin
def request_display_wake(identity):
    with lock:
        d = devices.get(identity)
        now = time.time()
        if not d or not display_wake_ready(d, now):
            abort(409)
        d['wake_request'] = now + 4
    return '', 204

@app.post('/api/devices/wake')
@admin
def request_all_display_wakes():
    with lock:
        now = time.time()
        ready = [d for d in devices.values() if display_wake_ready(d, now)]
        for d in ready:
            d['wake_request'] = now + 4
    return jsonify(queued=len(ready))

@app.get('/api/devices/<identity>/wake')
def poll_display_wake(identity):
    with lock:
        d = device(identity)
        session = request.headers.get('X-Display-Wake-Session', '')
        if not session or session != d.get('wake_session') or not display_wake_ready(d, time.time()):
            return '', 204
        return jsonify(wake=True) if d.pop('wake_request', 0) > time.time() else ('', 204)

@app.get('/api/devices/<identity>/commands')
def commands(identity):
    # A waiting companion receives new touch input as soon as it arrives.
    wait = max(0., min(request.args.get('wait', default=0., type=float) or 0., 8.))
    with commands_ready:
        d = device(identity)
        if wait and d['control'] and not d['commands']:
            commands_ready.wait_for(lambda: devices.get(identity) is not d or
                bool(d['commands']) or not d['control'], timeout=wait)
        if devices.get(identity) is not d: abort(404)
        result = [c for stamp,c in d['commands'] if time.time()-stamp < 3]
        d['commands'].clear()
        return jsonify(result if d['control'] else [])

@app.post('/api/devices/<identity>/commands')
@admin
def command(identity):
    payload=request.get_json()
    batch=payload.get('commands') if isinstance(payload,dict) and 'commands' in payload else [payload]
    if not isinstance(batch,list) or not 1<=len(batch)<=24:abort(400)
    try:batch=[remote_input.validate(c) for c in batch]
    except ValueError:abort(400)
    with lock:
        d=devices.get(identity)
        if not d or not d['control'] or time.time()-d['seen']>=20:abort(409)
        for c in batch:
            if c['type']=='release':d['commands'].clear()
            if c['type']=='move' and d['commands'] and d['commands'][-1][1]['type']=='move':d['commands'].pop()
            if len(d['commands'])>=49:
                d['commands'].clear();d['commands'].append((time.time(),{'type':'release'}))
            d['commands'].append((time.time(),c))
        commands_ready.notify_all()
    return '',204

@app.delete('/api/devices/<identity>')
@admin
def revoke(identity):
    with lock:
        try:device_registry.revoke(identity)
        except Exception:abort(503,description='Cannot persist revocation while the registry is unavailable. Retry shortly.')
        devices.pop(identity,None)
        push_registrations.revoked(identity)
        db.execute('DELETE FROM devices WHERE id=?',(identity,)); db.commit()
        audit(identity, 'revoked')
        purge_transfers(identity)
    return '',204

from extensions import install
purge_transfers = install(app, admin, device, devices, lock, DATA, audit)
from camera_routes import install as install_camera
install_camera(app, admin, device, devices, lock)
from companion_removal import install as install_removal
install_removal(app, admin, device, devices, lock, audit)

@app.get('/api/registry-status')
@admin
def registry_status():return jsonify(durable_devices=device_registry.ENABLED)

@app.get('/api/audit')
@admin
def audit_log():
    with lock:
        rows = db.execute('SELECT time,device,event FROM audit ORDER BY time DESC LIMIT 200').fetchall()
        return jsonify([dict(time=t,device=d,event=e) for t,d,e in rows])

if __name__ == '__main__':
    from waitress import serve
    threading.Thread(target=push_alerts.check_credentials,daemon=True).start()
    host = os.environ.get('TYDESK_HOST','127.0.0.1')
    print('ZDesk dashboard: http://' + host + ':8787')
    serve(app, host=host, port=int(os.environ.get('PORT', '8787')), threads=16)
