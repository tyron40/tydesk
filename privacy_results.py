"""Authenticated reporting for explicitly initiated device-local privacy probes."""
import time
from flask import request, jsonify, abort

def install(app, admin, device, devices, lock, db):
    with lock:
        db.execute("""CREATE TABLE IF NOT EXISTS privacy_results (
            id INTEGER PRIMARY KEY, device_id TEXT NOT NULL, created REAL NOT NULL,
            protocol TEXT NOT NULL, success INTEGER NOT NULL, report TEXT NOT NULL
        )""")
        db.execute("CREATE INDEX IF NOT EXISTS privacy_results_device ON privacy_results(device_id, created)")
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
