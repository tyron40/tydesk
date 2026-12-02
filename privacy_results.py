"""Authenticated reporting for explicitly initiated device-local privacy probes."""
import time
import secrets
from flask import request, jsonify, abort

def install(app, admin, device, devices, lock, db):
    with lock:
        db.execute("""CREATE TABLE IF NOT EXISTS privacy_results (
            id INTEGER PRIMARY KEY, device_id TEXT NOT NULL, created REAL NOT NULL,
            protocol TEXT NOT NULL, success INTEGER NOT NULL, report TEXT NOT NULL
        )""")
        db.execute("CREATE INDEX IF NOT EXISTS privacy_results_device ON privacy_results(device_id, created)")
        db.execute("""CREATE TABLE IF NOT EXISTS privacy_batches (
            id TEXT PRIMARY KEY, created REAL NOT NULL, expires REAL NOT NULL,
            cancelled REAL
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS privacy_batch_members (
            batch_id TEXT NOT NULL, device_id TEXT NOT NULL,
            PRIMARY KEY(batch_id, device_id)
        )""")
        db.commit()

    @app.post('/api/devices/<identity>/privacy-results')
    def submit_privacy_result(identity):
        if request.content_length is None or request.content_length > 8192:
            abort(413)
        with lock:
            device(identity)
            body = request.get_json(silent=True)
            if not isinstance(body, dict):
                abort(400)
            protocol, success, report = body.get('protocol'), body.get('success'), body.get('report')
            if protocol not in ('http', 'socks5') or type(success) is not bool or not isinstance(report, str) or not 1 <= len(report) <= 4096:
                abort(400)
            now = time.time()
            last = db.execute("SELECT MAX(created) FROM privacy_results WHERE device_id=?", (identity,)).fetchone()[0]
            if last is not None and now-last < 5:
                abort(429)
            db.execute("INSERT INTO privacy_results(device_id,created,protocol,success,report) VALUES (?,?,?,?,?)",
                       (identity, now, protocol, int(success), report))
            db.execute("DELETE FROM privacy_results WHERE created < ?", (now-30*86400,))
            db.commit()
        return '', 204

    @app.get('/api/devices/<identity>/privacy-results')
    @admin
    def get_privacy_results(identity):
        with lock:
            if identity not in devices:
                abort(404)
            rows = db.execute("SELECT created,protocol,success,report FROM privacy_results WHERE device_id=? ORDER BY id DESC LIMIT 20", (identity,)).fetchall()
        return jsonify([dict(created=t, protocol=p, success=bool(s), report=r) for t,p,s,r in rows])

    @app.post('/api/privacy-batches')
    @admin
    def create_privacy_batch():
        body = request.get_json(silent=True)
        ids = body.get('device_ids') if isinstance(body, dict) else None
        if not isinstance(ids, list) or not 1 <= len(ids) <= 14 or any(not isinstance(i, str) or not i or len(i)>128 for i in ids):
            abort(400)
        if len(set(ids)) != len(ids):
            abort(400)
        now = time.time()
        key = secrets.token_hex(16)
        with lock:
            if any(i not in devices for i in ids):
                abort(404)
            if db.execute("SELECT COUNT(*) FROM privacy_batches WHERE expires>? AND cancelled IS NULL", (now,)).fetchone()[0] >= 5:
                abort(429)
            with db:
                db.execute("DELETE FROM privacy_batch_members WHERE batch_id IN (SELECT id FROM privacy_batches WHERE created<?)", (now-30*86400,))
                db.execute("DELETE FROM privacy_batches WHERE created<?", (now-30*86400,))
                db.execute("INSERT INTO privacy_batches VALUES (?,?,?,NULL)", (key, now, now+300))
                db.executemany("INSERT INTO privacy_batch_members VALUES (?,?)", [(key,i) for i in ids])
        return jsonify(id=key, expires=now+300), 201

    @app.get('/api/privacy-batches/<key>')
    @admin
    def privacy_batch_status(key):
        with lock:
            batch = db.execute("SELECT created,expires,cancelled FROM privacy_batches WHERE id=?", (key,)).fetchone()
            if not batch:
                abort(404)
            start, expiry, cancelled = batch
            end = min(expiry, cancelled if cancelled is not None else expiry)
            members = db.execute("SELECT device_id FROM privacy_batch_members WHERE batch_id=? ORDER BY device_id", (key,)).fetchall()
            results = []
            for (identity,) in members:
                row = db.execute("SELECT created,protocol,success,report FROM privacy_results WHERE device_id=? AND created>=? AND created<=? ORDER BY id DESC LIMIT 1", (identity,start,end)).fetchone()
                item = dict(device_id=identity, name=devices.get(identity,{}).get('name',identity), status='awaiting_local_test')
                if row:
                    t,p,s,r = row
                    item.update(status='reported', created=t, protocol=p, success=bool(s), report=r)
                elif cancelled is not None:
                    item['status']='collection_cancelled'
                elif time.time()>=expiry:
                    item['status']='no_report'
                results.append(item)
        received = sum(i['status']=='reported' for i in results)
        return jsonify(id=key, created=start, expires=expiry, status='cancelled' if cancelled is not None else 'complete' if received==len(results) else 'expired' if time.time()>=expiry else 'collecting', received=received, total=len(results), results=results)

    @app.post('/api/privacy-batches/<key>/cancel')
    @admin
    def cancel_privacy_batch(key):
        with lock, db:
            if not db.execute("SELECT 1 FROM privacy_batches WHERE id=?", (key,)).fetchone():
                abort(404)
            db.execute("UPDATE privacy_batches SET cancelled=? WHERE id=? AND cancelled IS NULL AND expires>?", (time.time(),key,time.time()))
        return '', 204

    with lock:
        # Add compliance testing tables
        db.execute("""CREATE TABLE IF NOT EXISTS compliance_schedules (
            id INTEGER PRIMARY KEY,
            name TEXT UNIQUE NOT NULL,
            config_json TEXT NOT NULL,
            created REAL NOT NULL,
            enabled INTEGER DEFAULT 1,
            last_run REAL,
            next_run REAL
        )""")
        
        db.execute("""CREATE TABLE IF NOT EXISTS compliance_results (
            id INTEGER PRIMARY KEY,
            device_id TEXT NOT NULL,
            test_type TEXT NOT NULL,
            region TEXT NOT NULL,
            exit_ip TEXT,
            success INTEGER NOT NULL,
            timestamp REAL NOT NULL,
            raw_data TEXT,
            compliance_code TEXT
        )""")
        
        db.execute("""CREATE TABLE IF NOT EXISTS compliance_rotations (
            id INTEGER PRIMARY KEY,
            device_id TEXT NOT NULL,
            from_region TEXT,
            to_region TEXT NOT NULL,
            timestamp REAL NOT NULL,
            reason TEXT
        )""")
        
        db.commit()
