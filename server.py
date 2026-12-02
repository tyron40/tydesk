from flask import Flask, request, jsonify, render_template, session, redirect, url_for, flash
from flask_socketio import SocketIO
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from cryptography.fernet import Fernet
import json
import os
import secrets
import uuid
import sqlite3
import datetime
import threading
import logging
from functools import wraps

app = Flask(__name__)
app.secret_key = os.environ.get('SESSION_SECRET', os.urandom(32).hex())
socketio = SocketIO(app, cors_allowed_origins="*")

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///privacy_dashboard.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class User(db.Model, UserMixin):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), default='user')
    created_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Device(db.Model):
    __tablename__ = 'devices'
    id = db.Column(db.String(36), primary_key=True)
    name = db.Column(db.String(100))
    platform = db.Column(db.String(50))
    last_seen = db.Column(db.DateTime)
    results_count = db.Column(db.Integer, default=0)
    iproyal_configured = db.Column(db.Boolean, default=False)
    rotation_enabled = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)

class PrivacyResult(db.Model):
    __tablename__ = 'results'
    id = db.Column(db.Integer, primary_key=True)
    device_id = db.Column(db.String(36), db.ForeignKey('devices.id'))
    timestamp = db.Column(db.DateTime, default=datetime.datetime.utcnow)
    ip_address = db.Column(db.String(45))
    iproyal_connected = db.Column(db.Boolean)
    iproyal_ip = db.Column(db.String(45))
    response_time_ms = db.Column(db.Float)
    rotation_working = db.Column(db.Boolean)
    error_message = db.Column(db.Text)
    raw_data = db.Column(db.Text)

class IPRoyalCredential(db.Model):
    __tablename__ = 'iproyal_credentials'
    id = db.Column(db.Integer, primary_key=True)
    device_id = db.Column(db.String(36), db.ForeignKey('devices.id'), unique=True)
    protocol = db.Column(db.String(10), default='http')
    hostname = db.Column(db.String(100), default='geo.iproyal.com')
    port = db.Column(db.Integer, default=12321)
    username_encrypted = db.Column(db.Text)
    password_encrypted = db.Column(db.Text)
    rotation_enabled = db.Column(db.Boolean, default=True)
    last_used = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

class DeviceSession(db.Model):
    __tablename__ = 'sessions'
    id = db.Column(db.Integer, primary_key=True)
    device_id = db.Column(db.String(36), db.ForeignKey('devices.id'))
    session_id = db.Column(db.String(64), unique=True)
    ip_address = db.Column(db.String(45))
    user_agent = db.Column(db.Text)
    connected_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)
    last_active = db.Column(db.DateTime, default=datetime.datetime.utcnow)
    disconnected_at = db.Column(db.DateTime)

iproyal_cipher = None
IPROYAL_KEY_FILE = 'iproyal_key.key'
active_sessions = {}
socket_lock = threading.Lock()

def get_iproyal_cipher():
    global iproyal_cipher
    if iproyal_cipher is None:
        if os.path.exists(IPROYAL_KEY_FILE):
            with open(IPROYAL_KEY_FILE, 'rb') as f:
                key = f.read()
        else:
            key = Fernet.generate_key()
            with open(IPROYAL_KEY_FILE, 'wb') as f:
                f.write(key)
        
        iproyal_cipher = Fernet(key)
    return iproyal_cipher

def encrypt_credential(text):
    if not text:
        return None
    cipher = get_iproyal_cipher()
    return cipher.encrypt(text.encode()).decode()

def decrypt_credential(encrypted):
    if not encrypted:
        return None
    cipher = get_iproyal_cipher()
    try:
        return cipher.decrypt(encrypted.encode()).decode()
    except:
        return None

# Dashboard authentication uses the existing server password, not database accounts.
@login_manager.user_loader
def load_user(user_id):
    return None

class ServerPasswordUser(UserMixin):
    id = 'server-owner'
    username = 'admin'
    role = 'admin'

@login_manager.request_loader
def load_server_password(req):
    expected = os.environ.get('TYDESK_PASSWORD', '')
    header = req.headers.get('Authorization', '')
    if len(expected) >= 16 and header.startswith('Bearer ') and secrets.compare_digest(header[7:].encode('utf-8'), expected.encode('utf-8')):
        return ServerPasswordUser()
    return None

@login_manager.unauthorized_handler
def unauthorized():
    if request.path.startswith('/api/'):
        return jsonify({'error': 'Server password required'}), 401
    return redirect(url_for('index'))

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            return unauthorized()
        return f(*args, **kwargs)
    return decorated_function

with app.app_context():
    db.create_all()

@app.route('/')
def index():
    return render_template('index.html', durable_devices=False)

@app.route('/dashboard')
@login_required
def dashboard():
    total_devices = Device.query.count()
    total_results = PrivacyResult.query.count()
    active_proxies = Device.query.filter_by(iproyal_configured=True).count()
    
    recent_results = PrivacyResult.query.order_by(
        PrivacyResult.timestamp.desc()
    ).limit(20).all()
    
    return render_template('dashboard.html',
                         total_devices=total_devices,
                         total_results=total_results,
                         active_proxies=active_proxies,
                         recent_results=recent_results,
                         current_user=current_user)

@app.route('/login', methods=['GET', 'POST'])
def login():
    return redirect(url_for('index'), code=303)

@app.route('/logout')
def logout():
    logout_user()
    session.pop('user', None)
    return redirect(url_for('index'))

@app.get('/api/auth-check')
@login_required
def auth_check():
    return jsonify(authenticated=True)

# Independent dashboard connection settings; no proxy or device-control integration.
@app.get('/api/access-passcode')
@login_required
def compatibility_access_status():
    # Enrollment is not implemented by this backend. Report that explicitly.
    return jsonify(enabled=False, minimum_length=16, available=False)

@app.route('/api/devices', methods=['GET'])
@login_required
def get_devices():
    devices = Device.query.order_by(Device.last_seen.desc()).all()
    result = []
    for device in devices:
        result.append({
            'id': device.id,
            'name': device.name or device.id[:8],
            'platform': device.platform or 'Unknown',
            'last_seen': device.last_seen.isoformat() if device.last_seen else None,
            'results_count': device.results_count,
            'iproyal_configured': device.iproyal_configured,
            'rotation_enabled': device.rotation_enabled
        })
    return jsonify(result)

@app.route('/api/device/<device_id>', methods=['GET'])
@login_required
def get_device(device_id):
    device = Device.query.get(device_id)
    if not device:
        return jsonify({'error': 'Device not found'}), 404
    
    results = PrivacyResult.query.filter_by(device_id=device_id).order_by(
        PrivacyResult.timestamp.desc()
    ).limit(50).all()
    
    device_data = {
        'id': device.id,
        'name': device.name,
        'platform': device.platform,
        'last_seen': device.last_seen.isoformat() if device.last_seen else None,
        'created_at': device.created_at.isoformat(),
        'results_count': device.results_count,
        'iproyal_configured': device.iproyal_configured,
        'rotation_enabled': device.rotation_enabled
    }
    
    results_data = []
    for result in results:
        results_data.append({
            'id': result.id,
            'timestamp': result.timestamp.isoformat(),
            'ip_address': result.ip_address,
            'iproyal_connected': result.iproyal_connected,
            'iproyal_ip': result.iproyal_ip,
            'response_time_ms': result.response_time_ms,
            'rotation_working': result.rotation_working,
            'error_message': result.error_message
        })
    
    return jsonify({
        'device': device_data,
        'recent_results': results_data
    })

@app.route('/api/iproyal/status/<device_id>', methods=['GET'])
def iproyal_status(device_id):
    device = Device.query.get(device_id)
    if not device:
        device = Device(id=device_id)
        db.session.add(device)
        db.session.commit()
    
    credential = IPRoyalCredential.query.filter_by(device_id=device_id).first()
    has_credentials = credential is not None
    
    return jsonify({
        'has_credentials': has_credentials,
        'device_exists': True,
        'rotation_enabled': device.rotation_enabled if device else False,
        'last_used': credential.last_used.isoformat() if credential and credential.last_used else None
    })

@app.route('/api/iproyal/credentials', methods=['GET', 'POST', 'PUT'])
def iproyal_credentials():
    if request.method == 'GET':
        device_id = request.args.get('device_id')
        if not device_id:
            return jsonify({'error': 'device_id required'}), 400
        
        credential = IPRoyalCredential.query.filter_by(device_id=device_id).first()
        if not credential:
            return jsonify({}), 404
        
        device = Device.query.get(device_id)
        if device:
            device.iproyal_configured = True
            db.session.commit()
        
        return jsonify({
            device_id: {
                'protocol': credential.protocol,
                'hostname': credential.hostname,
                'port': credential.port,
                'username': credential.username_encrypted,
                'password': credential.password_encrypted,
                'rotation_enabled': credential.rotation_enabled
            }
        })
    
    elif request.method == 'POST':
        data = request.json
        device_id = data.get('device_id')
        if not device_id:
            return jsonify({'error': 'device_id required'}), 400
        
        protocol = data.get('protocol', 'http')
        username = data.get('username', '')
        password = data.get('password', '')
        rotation_enabled = data.get('rotation_enabled', True)
        
        if not username or not password:
            return jsonify({'error': 'username and password required'}), 400
        
        credential = IPRoyalCredential.query.filter_by(device_id=device_id).first()
        
        if credential:
            credential.protocol = protocol
            credential.username_encrypted = encrypt_credential(username)
            credential.password_encrypted = encrypt_credential(password)
            credential.rotation_enabled = rotation_enabled
            credential.updated_at = datetime.datetime.utcnow()
        else:
            credential = IPRoyalCredential(
                device_id=device_id,
                protocol=protocol,
                hostname='geo.iproyal.com',
                port=12321,
                username_encrypted=encrypt_credential(username),
                password_encrypted=encrypt_credential(password),
                rotation_enabled=rotation_enabled
            )
            db.session.add(credential)
        
        device = Device.query.get(device_id)
        if not device:
            device = Device(id=device_id, iproyal_configured=True)
            db.session.add(device)
        else:
            device.iproyal_configured = True
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'IPRoyal credentials saved',
            'device_id': device_id
        })
    
    elif request.method == 'PUT':
        data = request.json
        protocol = data.get('protocol', 'http')
        username = data.get('username', '')
        password = data.get('password', '')
        rotation_enabled = data.get('rotation_enabled', True)
        
        if not username or not password:
            return jsonify({'error': 'username and password required'}), 400
        
        all_devices = Device.query.all()
        updated_count = 0
        
        for device in all_devices:
            credential = IPRoyalCredential.query.filter_by(device_id=device.id).first()
            
            if credential:
                credential.protocol = protocol
                credential.username_encrypted = encrypt_credential(username)
                credential.password_encrypted = encrypt_credential(password)
                credential.rotation_enabled = rotation_enabled
                credential.updated_at = datetime.datetime.utcnow()
            else:
                credential = IPRoyalCredential(
                    device_id=device.id,
                    protocol=protocol,
                    hostname='geo.iproyal.com',
                    port=12321,
                    username_encrypted=encrypt_credential(username),
                    password_encrypted=encrypt_credential(password),
                    rotation_enabled=rotation_enabled
                )
                db.session.add(credential)
            
            device.iproyal_configured = True
            updated_count += 1
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'IPRoyal credentials pushed to {updated_count} devices',
            'updated_count': updated_count
        })

@app.route('/api/iproyal/rotation/<device_id>/enable', methods=['POST'])
def enable_rotation(device_id):
    device = Device.query.get(device_id)
    if not device:
        return jsonify({'error': 'Device not found'}), 404
    
    device.rotation_enabled = True
    
    credential = IPRoyalCredential.query.filter_by(device_id=device_id).first()
    if credential:
        credential.rotation_enabled = True
        credential.updated_at = datetime.datetime.utcnow()
    
    db.session.commit()
    
    socketio.emit('rotation_status_changed', {
        'device_id': device_id,
        'rotation_enabled': True
    })
    
    return jsonify({'success': True, 'rotation_enabled': True})

@app.route('/api/iproyal/rotation/<device_id>/disable', methods=['POST'])
def disable_rotation(device_id):
    device = Device.query.get(device_id)
    if not device:
        return jsonify({'error': 'Device not found'}), 404
    
    device.rotation_enabled = False
    
    credential = IPRoyalCredential.query.filter_by(device_id=device_id).first()
    if credential:
        credential.rotation_enabled = False
        credential.updated_at = datetime.datetime.utcnow()
    
    db.session.commit()
    
    socketio.emit('rotation_status_changed', {
        'device_id': device_id,
        'rotation_enabled': False
    })
    
    return jsonify({'success': True, 'rotation_enabled': False})

@app.route('/api/results', methods=['POST'])
def submit_results():
    try:
        data = request.json
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        device_id = data.get('device_id')
        if not device_id:
            device_id = str(uuid.uuid4())
            data['device_id'] = device_id
        
        device = Device.query.get(device_id)
        if not device:
            device = Device(id=device_id)
            db.session.add(device)
        
        device.last_seen = datetime.datetime.utcnow()
        
        if data.get('network_tests'):
            device.platform = data['network_tests'].get('platform')
        
        iproyal_status = data.get('iproyal_status', {})
        
        result = PrivacyResult(
            device_id=device_id,
            timestamp=datetime.datetime.utcnow(),
            ip_address=iproyal_status.get('ip_address'),
            iproyal_connected=iproyal_status.get('connected', False),
            iproyal_ip=iproyal_status.get('ip_address'),
            response_time_ms=iproyal_status.get('response_time_ms'),
            rotation_working=iproyal_status.get('rotation_working', False),
            error_message=iproyal_status.get('error'),
            raw_data=json.dumps(data)
        )
        
        db.session.add(result)
        device.results_count = PrivacyResult.query.filter_by(device_id=device_id).count()
        
        db.session.commit()
        
        socketio.emit('new_result', {
            'device_id': device_id,
            'timestamp': result.timestamp.isoformat(),
            'ip_address': result.ip_address,
            'iproyal_connected': result.iproyal_connected,
            'error_message': result.error_message
        })
        
        credential = IPRoyalCredential.query.filter_by(device_id=device_id).first()
        if credential:
            credential.last_used = datetime.datetime.utcnow()
            db.session.commit()
        
        return jsonify({
            'success': True,
            'device_id': device_id,
            'result_id': result.id
        }), 201
        
    except Exception as e:
        logger.error(f"Error submitting results: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/results/latest', methods=['GET'])
@login_required
def get_latest_results():
    limit = request.args.get('limit', 100, type=int)
    
    results = PrivacyResult.query.order_by(
        PrivacyResult.timestamp.desc()
    ).limit(limit).all()
    
    formatted_results = []
    for result in results:
        formatted_results.append({
            'id': result.id,
            'device_id': result.device_id,
            'timestamp': result.timestamp.isoformat(),
            'ip_address': result.ip_address,
            'iproyal_connected': result.iproyal_connected,
            'iproyal_ip': result.iproyal_ip,
            'response_time_ms': result.response_time_ms,
            'rotation_working': result.rotation_working,
            'error_message': result.error_message
        })
    
    return jsonify(formatted_results)

@app.route('/api/results/device/<device_id>', methods=['GET'])
@login_required
def get_device_results(device_id):
    limit = request.args.get('limit', 50, type=int)
    
    results = PrivacyResult.query.filter_by(
        device_id=device_id
    ).order_by(PrivacyResult.timestamp.desc()).limit(limit).all()
    
    formatted_results = []
    for result in results:
        formatted_results.append({
            'id': result.id,
            'timestamp': result.timestamp.isoformat(),
            'ip_address': result.ip_address,
            'iproyal_connected': result.iproyal_connected,
            'iproyal_ip': result.iproyal_ip,
            'response_time_ms': result.response_time_ms,
            'rotation_working': result.rotation_working,
            'error_message': result.error_message
        })
    
    return jsonify(formatted_results)

@app.route('/api/stats')
@login_required
def get_stats():
    total_devices = Device.query.count()
    total_results = PrivacyResult.query.count()
    active_proxies = Device.query.filter_by(iproyal_configured=True).count()
    failed_tests = PrivacyResult.query.filter_by(iproyal_connected=False).count()
    
    recent_hour = datetime.datetime.utcnow() - datetime.timedelta(hours=1)
    recent_results = PrivacyResult.query.filter(
        PrivacyResult.timestamp >= recent_hour
    ).count()
    
    return jsonify({
        'total_devices': total_devices,
        'total_results': total_results,
        'active_proxies': active_proxies,
        'failed_tests': failed_tests,
        'recent_results_1h': recent_results,
        'success_rate': ((total_results - failed_tests) / total_results * 100) if total_results > 0 else 0
    })

@app.route('/api/admin/users', methods=['GET', 'POST'])
@admin_required
def manage_users():
    if request.method == 'GET':
        users = User.query.all()
        result = []
        for user in users:
            result.append({
                'id': user.id,
                'username': user.username,
                'role': user.role,
                'created_at': user.created_at.isoformat()
            })
        return jsonify(result)
    
    elif request.method == 'POST':
        data = request.json
        username = data.get('username')
        password = data.get('password')
        role = data.get('role', 'user')
        
        if not username or not password:
            return jsonify({'error': 'username and password required'}), 400
        
        if User.query.filter_by(username=username).first():
            return jsonify({'error': 'Username already exists'}), 409
        
        user = User(username=username, role=role)
        user.set_password(password)
        
        db.session.add(user)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'User {username} created',
            'user_id': user.id
        }), 201

@app.route('/api/admin/reset_password', methods=['POST'])
@admin_required
def reset_password():
    data = request.json
    username = data.get('username')
    new_password = data.get('new_password')
    
    if not username or not new_password:
        return jsonify({'error': 'username and new_password required'}), 400
    
    user = User.query.filter_by(username=username).first()
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    user.set_password(new_password)
    db.session.commit()
    
    return jsonify({'success': True, 'message': f'Password reset for {username}'})

@socketio.on('connect')
def handle_connect():
    device_id = request.args.get('device_id')
    if device_id:
        session_id = str(uuid.uuid4())
        session['session_id'] = session_id
        
        device_session = DeviceSession(
            device_id=device_id,
            session_id=session_id,
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent')
        )
        db.session.add(device_session)
        db.session.commit()
        
        with socket_lock:
            active_sessions[session_id] = {
                'device_id': device_id,
                'connected_at': datetime.datetime.utcnow()
            }
        
        socketio.emit('device_connected', {
            'device_id': device_id,
            'session_id': session_id,
            'timestamp': datetime.datetime.utcnow().isoformat()
        })

@socketio.on('disconnect')
def handle_disconnect():
    session_id = session.get('session_id')
    if session_id:
        device_session = DeviceSession.query.filter_by(session_id=session_id).first()
        if device_session:
            device_session.disconnected_at = datetime.datetime.utcnow()
            db.session.commit()
        
        with socket_lock:
            if session_id in active_sessions:
                active_sessions.pop(session_id)
        
        socketio.emit('device_disconnected', {
            'session_id': session_id,
            'timestamp': datetime.datetime.utcnow().isoformat()
        })

def cleanup_old_sessions():
    with app.app_context():
        twenty_minutes_ago = datetime.datetime.utcnow() - datetime.timedelta(minutes=20)
        
        old_sessions = DeviceSession.query.filter(
            DeviceSession.disconnected_at.is_(None),
            DeviceSession.last_active < twenty_minutes_ago
        ).all()
        
        for old_session in old_sessions:
            old_session.disconnected_at = datetime.datetime.utcnow()
        
        DeviceSession.query.filter(
            DeviceSession.disconnected_at.isnot(None),
            DeviceSession.disconnected_at < twenty_minutes_ago
        ).delete()
        
        db.session.commit()

@app.errorhandler(404)
def not_found(error):
    return jsonify({'error': 'Not found'}), 404

@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    logger.error(f"Internal error: {str(error)}")
    return jsonify({'error': 'Internal server error'}), 500

if __name__ == '__main__':
    import atexit
    
    def cleanup():
        with socket_lock:
            active_sessions.clear()
    
    atexit.register(cleanup)
    
    cleanup_thread = threading.Thread(target=cleanup_old_sessions)
    cleanup_thread.daemon = True
    cleanup_thread.start()
    
    print("Starting server at http://localhost:5000")
    print("Dashboard authentication: server password")
    socketio.run(app, host='0.0.0.0', port=5000, debug=True, allow_unsafe_werkzeug=True)
