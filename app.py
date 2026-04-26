from flask import Flask, render_template, request, jsonify, send_file, session, redirect, url_for, Response
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from flask_cors import CORS
import os
import json
import secrets
import subprocess
import threading
import random
import string
import time
from datetime import datetime, timedelta
import zipfile
import io
import shutil
import re
import socket
import psutil
import base64
import signal
import fcntl

app = Flask(__name__)
CORS(app)
app.secret_key = 'd5m_hosting_secure_key_2026'
app.config['MAX_CONTENT_LENGTH'] = 500 * 1024 * 1024

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, 'data')
USERS_FILE = os.path.join(DATA_DIR, 'users.json')
PROJECTS_FILE = os.path.join(DATA_DIR, 'projects.json')
LOGS_DIR = os.path.join(DATA_DIR, 'logs')
UPLOADS_DIR = os.path.join(DATA_DIR, 'uploads')
PROFILES_DIR = os.path.join(DATA_DIR, 'profiles')
VENVS_DIR = os.path.join(DATA_DIR, 'venvs')
TICKETS_FILE = os.path.join(DATA_DIR, 'tickets.json')
ANNOUNCEMENTS_FILE = os.path.join(DATA_DIR, 'announcements.json')

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(LOGS_DIR, exist_ok=True)
os.makedirs(UPLOADS_DIR, exist_ok=True)
os.makedirs(PROFILES_DIR, exist_ok=True)
os.makedirs(VENVS_DIR, exist_ok=True)

if not os.path.exists(TICKETS_FILE):
    with open(TICKETS_FILE, 'w') as f: json.dump({}, f)
if not os.path.exists(ANNOUNCEMENTS_FILE):
    with open(ANNOUNCEMENTS_FILE, 'w') as f: json.dump([], f)

def load_tickets():
    with open(TICKETS_FILE, 'r') as f: return json.load(f)

def save_tickets(tickets):
    with open(TICKETS_FILE, 'w') as f: json.dump(tickets, f, indent=2)

def load_announcements():
    with open(ANNOUNCEMENTS_FILE, 'r') as f: return json.load(f)

def save_announcements(anns):
    with open(ANNOUNCEMENTS_FILE, 'w') as f: json.dump(anns, f, indent=2)

running_processes = {}

def cleanup_zombie_processes():
    """Clean up any zombie processes"""
    global running_processes
    dead_processes = []
    
    for project_id, proc_info in list(running_processes.items()):
        process = proc_info['process']
        if process.poll() is not None:  # Process has exited
            dead_processes.append(project_id)
            # Close log handle if still open
            if proc_info.get('log_handle'):
                try:
                    proc_info['log_handle'].close()
                except:
                    pass
    
    # Remove dead processes from tracking
    for project_id in dead_processes:
        del running_processes[project_id]
    
    return len(dead_processes)

if not os.path.exists(USERS_FILE):
    with open(USERS_FILE, 'w') as f:
        json.dump({
            'H4RDIXX': {
                'password': generate_password_hash('H4XDEVX'),
                'role': 'admin',
                'expiry': None,
                'name': 'H4RDIXX',
                'bio': 'System Administrator',
                'profile_picture': '',
                'limits': {
                    'max_projects': 999999,
                    'max_ram_mb': 999999,
                    'max_cpu_percent': 100
                },
                'created_by': 'system'
            },
            'D5M': {
                'password': generate_password_hash('D5MADMINX'),
                'role': 'admin',
                'expiry': None,
                'name': 'D5M',
                'bio': 'System Administrator',
                'profile_picture': '',
                'limits': {
                    'max_projects': 999999,
                    'max_ram_mb': 999999,
                    'max_cpu_percent': 100
                },
                'created_by': 'system'
            }
        }, f)

if not os.path.exists(PROJECTS_FILE):
    with open(PROJECTS_FILE, 'w') as f:
        json.dump({}, f)

import fcntl

def load_users():
    """Load users with file locking"""
    try:
        with open(USERS_FILE, 'r') as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_SH)  # Shared lock for reading
            data = json.load(f)
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
            return data
    except:
        return {}

def save_users(users):
    """Save users with file locking"""
    with open(USERS_FILE, 'w') as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)  # Exclusive lock for writing
        json.dump(users, f, indent=2)
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)

def load_projects():
    """Load projects with file locking"""
    try:
        with open(PROJECTS_FILE, 'r') as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_SH)
            data = json.load(f)
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
            return data
    except:
        return {}

def save_projects(projects):
    """Save projects with file locking"""
    with open(PROJECTS_FILE, 'w') as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        json.dump(projects, f, indent=2)
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)

def check_user_expired(username):
    if username in ['D5M', 'H4RDIXX']:
        return False
    users = load_users()
    if username not in users:
        return True
    
    expiry = users[username].get('expiry')
    if expiry is None:
        return False
    
    expiry_date = datetime.fromisoformat(expiry)
    return datetime.now() > expiry_date

def get_time_remaining(expiry_str):
    if not expiry_str:
        return None
    
    expiry = datetime.fromisoformat(expiry_str)
    now = datetime.now()
    delta = expiry - now
    
    if delta.total_seconds() <= 0:
        return {'expired': True, 'days': 0, 'hours': 0}
    
    days = delta.days
    hours = delta.seconds // 3600
    
    return {
        'expired': False,
        'days': days,
        'hours': hours,
        'total_hours': int(delta.total_seconds() / 3600)
    }

def get_user_project_count(username):
    projects = load_projects()
    return sum(1 for p in projects.values() if p['owner'] == username)

def get_system_resources():
    cpu_percent = psutil.cpu_percent(interval=1)
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage('/')
    
    return {
        'cpu_percent': cpu_percent,
        'ram_total_gb': round(memory.total / (1024**3), 2),
        'ram_used_gb': round(memory.used / (1024**3), 2),
        'ram_percent': memory.percent,
        'disk_total_gb': round(disk.total / (1024**3), 2),
        'disk_used_gb': round(disk.used / (1024**3), 2),
        'disk_percent': disk.percent
    }

def check_user_limits(username):
    if username in ['D5M', 'H4RDIXX']:
        return {'allowed': True}
    users = load_users()
    if username not in users:
        return {'allowed': False, 'reason': 'User not found'}
    
    user_data = users[username]
    limits = user_data.get('limits', {})
    max_projects = limits.get('max_projects', 5)
    
    current_projects = get_user_project_count(username)
    
    if current_projects >= max_projects:
        return {
            'allowed': False,
            'reason': f'Project limit reached ({current_projects}/{max_projects})'
        }
    
    return {'allowed': True}

def is_port_in_use(port):
    """Check if a port is in use by trying to bind to it"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            # Try to bind to the port
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(('0.0.0.0', port))
            return False  # Port is free
        except socket.error:
            return True  # Port is in use

def get_available_port(start_port=3000):
    """Find an available port, checking both running projects and actual port usage"""
    projects = load_projects()
    used_ports = set()
    
    # Add ports from running projects
    for project in projects.values():
        if 'port' in project:
            used_ports.add(project['port'])
    
    # Reserve port 5000 for Flask main app
    used_ports.add(5000)
    
    port = start_port
    max_attempts = 1000  # Prevent infinite loop
    attempts = 0
    
    while attempts < max_attempts:
        # Skip if port is in our used_ports set
        if port in used_ports:
            port += 1
            if port > 65535:  # Use full port range
                port = 3000
            attempts += 1
            continue
        
        # Check if port is actually free
        if not is_port_in_use(port):
            return port
        
        port += 1
        if port > 65535:  # Use full port range
            port = 3000
        attempts += 1
    
    # If we couldn't find a port, return a random high port
    import random
    return random.randint(10000, 65000)

def generate_project_id():
    return ''.join(random.choices(string.ascii_lowercase + string.digits, k=12))

BUILTIN_MODULES = {
    'abc', 'aifc', 'argparse', 'array', 'ast', 'asynchat', 'asyncio', 'asyncore',
    'atexit', 'audioop', 'base64', 'bdb', 'binascii', 'binhex', 'bisect', 'builtins',
    'bz2', 'calendar', 'cgi', 'cgitb', 'chunk', 'cmath', 'cmd', 'code', 'codecs',
    'codeop', 'collections', 'colorsys', 'compileall', 'concurrent', 'configparser',
    'contextlib', 'contextvars', 'copy', 'copyreg', 'cProfile', 'crypt', 'csv',
    'ctypes', 'curses', 'dataclasses', 'datetime', 'dbm', 'decimal', 'difflib',
    'dis', 'distutils', 'doctest', 'email', 'encodings', 'enum', 'errno',
    'faulthandler', 'fcntl', 'filecmp', 'fileinput', 'fnmatch', 'fractions',
    'ftplib', 'functools', 'gc', 'getopt', 'getpass', 'gettext', 'glob', 'graphlib',
    'grp', 'gzip', 'hashlib', 'heapq', 'hmac', 'html', 'http', 'imaplib', 'imghdr',
    'imp', 'importlib', 'inspect', 'io', 'ipaddress', 'itertools', 'json',
    'keyword', 'lib2to3', 'linecache', 'locale', 'logging', 'lzma', 'mailbox',
    'mailcap', 'marshal', 'math', 'mimetypes', 'mmap', 'modulefinder', 'msilib',
    'msvcrt', 'multiprocessing', 'netrc', 'nis', 'nntplib', 'numbers', 'operator',
    'optparse', 'os', 'ossaudiodev', 'parser', 'pathlib', 'pdb', 'pickle', 'pickletools',
    'pipes', 'pkgutil', 'platform', 'plistlib', 'poplib', 'posix', 'posixpath', 'pprint',
    'profile', 'pstats', 'pty', 'pwd', 'py_compile', 'pyclbr', 'pydoc', 'queue', 'quopri',
    'random', 're', 'readline', 'reprlib', 'resource', 'rlcompleter', 'runpy',
    'sched', 'secrets', 'select', 'selectors', 'shelve', 'shlex', 'shutil', 'signal',
    'site', 'smtpd', 'smtplib', 'sndhdr', 'socket', 'socketserver', 'spwd', 'sqlite3',
    'ssl', 'stat', 'statistics', 'string', 'stringprep', 'struct', 'subprocess',
    'sunau', 'symbol', 'symtable', 'sys', 'sysconfig', 'syslog', 'tabnanny', 'tarfile',
    'telnetlib', 'tempfile', 'termios', 'test', 'textwrap', 'threading', 'time',
    'timeit', 'tkinter', 'token', 'tokenize', 'tomllib', 'trace', 'traceback',
    'tracemalloc', 'tty', 'turtle', 'turtledemo', 'types', 'typing', 'unicodedata',
    'unittest', 'urllib', 'uu', 'uuid', 'venv', 'warnings', 'wave', 'weakref',
    'webbrowser', 'winreg', 'winsound', 'wsgiref', 'xdrlib', 'xml', 'xmlrpc',
    'zipapp', 'zipfile', 'zipimport', 'zlib', 'zoneinfo',
}

PIP_MAPPING = {
    "cv2": "opencv-python", "PIL": "Pillow", "yaml": "PyYAML", "dotenv": "python-dotenv",
    "flask": "Flask", "requests": "requests", "numpy": "numpy", "pandas": "pandas",
    "matplotlib": "matplotlib", "sklearn": "scikit-learn", "bs4": "beautifulsoup4",
    "telebot": "pyTelegramBotAPI", "discord": "discord.py", "aiogram": "aiogram",
    "fastapi": "fastapi", "uvicorn": "uvicorn", "pydantic": "pydantic",
    "sqlalchemy": "SQLAlchemy", "redis": "redis", "pymongo": "pymongo",
    "mysql": "mysql-connector-python", "psycopg2": "psycopg2-binary",
    "Crypto": "pycryptodome", "crypto": "pycryptodome", "telegram": "python-telegram-bot",
    "googlesearch": "google", "google": "google-api-python-client", "jwt": "PyJWT",
    "aiohttp": "aiohttp", "pyrogram": "pyrogram", "tgcrypto": "tgcrypto",
    "colorama": "colorama", "rich": "rich", "httpx": "httpx", "selenium": "selenium",
    "playwright": "playwright", "scrapy": "scrapy", "lxml": "lxml",
    "openpyxl": "openpyxl", "xlrd": "xlrd", "pygame": "pygame",
    "kivy": "kivy", "pyautogui": "pyautogui", "pyperclip": "pyperclip",
    "qrcode": "qrcode", "barcode": "python-barcode", "pillow": "Pillow",
    "image": "Pillow", "boto3": "boto3", "botocore": "botocore",
    "stripe": "stripe", "twilio": "twilio", "sendgrid": "sendgrid",
}

def detect_imports(project_path):
    detected_imports = set()
    
    for root, dirs, files in os.walk(project_path):
        dirs[:] = [d for d in dirs if d not in ['venv', '__pycache__', '.git', 'node_modules']]
        for file in files:
            if file.endswith(".py"):
                filepath = os.path.join(root, file)
                try:
                    with open(filepath, "r", encoding="utf-8", errors='ignore') as f:
                        content = f.read()
                        import_pattern = r"^\s*(?:import|from)\s+([a-zA-Z0-9_]+)"
                        matches = re.findall(import_pattern, content, re.MULTILINE)
                        detected_imports.update(matches)
                except:
                    pass
    
    return detected_imports

def get_pip_packages(imports):
    packages = set()
    for imp in imports:
        imp_lower = imp.lower()
        base_module = imp.split('.')[0]
        
        if base_module.lower() in BUILTIN_MODULES:
            continue
        
        if imp in PIP_MAPPING:
            packages.add(PIP_MAPPING[imp])
        elif imp_lower in PIP_MAPPING:
            packages.add(PIP_MAPPING[imp_lower])
        else:
            packages.add(imp)
    
    return packages

def create_virtualenv(project_id):
    venv_path = os.path.join(VENVS_DIR, project_id)
    if os.path.exists(venv_path):
        shutil.rmtree(venv_path)
    
    try:
        subprocess.run(['python3', '-m', 'venv', venv_path], check=True, capture_output=True)
        return venv_path
    except Exception as e:
        print(f"Error creating venv: {e}")
        return None

def install_packages_in_venv(venv_path, packages, log_file):
    pip_path = os.path.join(venv_path, 'bin', 'pip')
    
    with open(log_file, 'a') as log:
        log.write(f"\n=== Installing packages: {', '.join(packages)} ===\n")
    
    for package in packages:
        try:
            result = subprocess.run(
                [pip_path, 'install', '--no-cache-dir', package],
                capture_output=True,
                text=True,
                timeout=120
            )
            with open(log_file, 'a') as log:
                if result.returncode == 0:
                    log.write(f"[OK] Installed: {package}\n")
                else:
                    log.write(f"[WARN] Failed to install {package}: {result.stderr}\n")
        except Exception as e:
            with open(log_file, 'a') as log:
                log.write(f"[ERROR] {package}: {str(e)}\n")

def start_project(project_id, project_path, port, main_file, project_type, python_version='3.11'):
    global running_processes
    
    # ✅ CHECK IF PORT IS IN USE AND GET A FREE ONE
    original_port = port
    if is_port_in_use(port):
        port = get_available_port(port + 1)
        print(f"[INFO] Port {original_port} is in use, using {port} instead")
    
    log_file = os.path.join(LOGS_DIR, f"{project_id}.log")
    
    with open(log_file, 'w') as log:
        log.write(f"=== Project Started at {datetime.now().isoformat()} ===\n")
        log.write(f"Type: {project_type}, Port: {port}, Main: {main_file}\n")
        if original_port != port:
            log.write(f"[INFO] Port changed from {original_port} to {port} (original was in use)\n")
        log.write("\n")
    
    venv_path = os.path.join(VENVS_DIR, project_id)
    if not os.path.exists(venv_path):
        with open(log_file, 'a') as log:
            log.write("Creating virtual environment...\n")
        venv_path = create_virtualenv(project_id)
        if not venv_path:
            with open(log_file, 'a') as log:
                log.write("[ERROR] Failed to create virtual environment\n")
            return {'success': False, 'error': 'Failed to create virtual environment'}
    
    with open(log_file, 'a') as log:
        log.write("Detecting imports...\n")
    
    detected_imports = detect_imports(project_path)
    pip_packages = get_pip_packages(detected_imports)
    
    requirements_path = os.path.join(project_path, 'requirements.txt')
    if os.path.exists(requirements_path):
        try:
            with open(requirements_path, 'r') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#'):
                        pkg_name = re.split(r'[=<>!~]', line)[0].strip()
                        pip_packages.add(pkg_name)
        except:
            pass
    
    base_packages = {'flask', 'requests', 'gunicorn'}
    if project_type == 'fastapi':
        base_packages.update({'fastapi', 'uvicorn'})
    
    pip_packages.update(base_packages)
    
    with open(log_file, 'a') as log:
        log.write(f"Detected packages: {', '.join(pip_packages)}\n")
    
    install_packages_in_venv(venv_path, pip_packages, log_file)
    
    python_path = os.path.join(venv_path, 'bin', 'python')
    
    env = os.environ.copy()
    env['PORT'] = str(port)
    env['VIRTUAL_ENV'] = venv_path
    env['PATH'] = os.path.join(venv_path, 'bin') + ':' + env.get('PATH', '')
    
    main_file_path = os.path.join(project_path, main_file)
    if not os.path.exists(main_file_path):
        for entry_point in ['main.py', 'app.py', 'server.py', 'bot.py', 'run.py']:
            if os.path.exists(os.path.join(project_path, entry_point)):
                main_file = entry_point
                main_file_path = os.path.join(project_path, main_file)
                break
    
    if not os.path.exists(main_file_path):
        with open(log_file, 'a') as log:
            log.write(f"[ERROR] Main file not found: {main_file}\n")
        return {'success': False, 'error': f'Main file not found: {main_file}'}
    
    if project_type == 'html':
        cmd = [python_path, '-m', 'http.server', str(port)]
    elif project_type == 'fastapi':
        module_name = main_file.replace('.py', '')
        cmd = [os.path.join(venv_path, 'bin', 'uvicorn'), f'{module_name}:app', '--host', '0.0.0.0', '--port', str(port)]
    elif project_type == 'flask':
        # Flask apps
        cmd = [python_path, main_file]
        env['FLASK_APP'] = main_file
        env['FLASK_RUN_PORT'] = str(port)
        env['FLASK_RUN_HOST'] = '0.0.0.0'
    else:
        # Regular Python scripts
        cmd = [python_path, main_file]
        with open(log_file, 'a') as log:
            log.write(f"\n[INFO] Running regular Python script - will exit after completion\n")
            log.write(f"[INFO] If this is a web server, select 'Flask Web' or 'FastAPI' type\n\n")
    
    with open(log_file, 'a') as log:
        log.write(f"\n=== Starting: {' '.join(cmd)} ===\n\n")
    
    try:
        log_handle = open(log_file, 'a')
        process = subprocess.Popen(
            cmd,
            cwd=project_path,
            env=env,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            start_new_session=True
        )
        
        running_processes[project_id] = {
            'process': process,
            'log_handle': log_handle,
            'pid': process.pid
        }
        
        time.sleep(1)
        
        if process.poll() is not None:
            log_handle.close()
            
            # Read last 20 lines of log to get actual error
            try:
                with open(log_file, 'r', encoding='utf-8', errors='ignore') as f:
                    lines = f.readlines()
                    last_lines = ''.join(lines[-20:])
            except:
                last_lines = ''
            
            with open(log_file, 'a') as log:
                log.write(f"\n[ERROR] Process exited with code: {process.returncode}\n")
            
            # Better error message
            error_msg = f'Process exited immediately (code: {process.returncode})'
            
            # Check for common errors
            if 'Address already in use' in last_lines or 'port' in last_lines.lower():
                error_msg = f'Port {port} is already in use'
            elif 'ModuleNotFoundError' in last_lines or 'ImportError' in last_lines:
                error_msg = 'Missing Python package - check logs'
            elif 'FileNotFoundError' in last_lines:
                error_msg = 'Main file not found'
            elif 'SyntaxError' in last_lines:
                error_msg = 'Syntax error in code - check logs'
            
            return {'success': False, 'error': error_msg, 'logs': last_lines[-500:]}
        
        return {'success': True, 'pid': process.pid, 'port': port}
        
    except Exception as e:
        with open(log_file, 'a') as log:
            log.write(f"\n[ERROR] Failed to start: {str(e)}\n")
        return {'success': False, 'error': str(e)}

def stop_project(project_id):
    global running_processes
    
    if project_id in running_processes:
        proc_info = running_processes[project_id]
        process = proc_info['process']
        log_handle = proc_info.get('log_handle')
        
        # Try graceful termination first (SIGTERM)
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGTERM)
        except:
            try:
                process.terminate()
            except:
                pass
        
        # Wait for graceful shutdown
        try:
            process.wait(timeout=5)
        except:
            # Force kill if didn't terminate
            try:
                os.killpg(os.getpgid(process.pid), signal.SIGKILL)
            except:
                try:
                    process.kill()
                except:
                    pass
            
            # Final wait
            try:
                process.wait(timeout=2)
            except:
                pass
        
        # Close log handle
        if log_handle:
            try:
                log_handle.close()
            except:
                pass
        
        # Remove from tracking
        del running_processes[project_id]
        
        # Give OS time to fully release resources
        time.sleep(0.5)
        
        return True
    
    return False

def restart_project(project_id):
    projects = load_projects()
    if project_id not in projects:
        return {'success': False, 'error': 'Project not found'}
    
    project = projects[project_id]
    port = project['port']
    
    # Stop the project
    stop_project(project_id)
    
    # Wait longer for the process to fully terminate
    time.sleep(2)
    
    # Wait for port to be free (max 10 seconds)
    max_wait = 10
    waited = 0
    while waited < max_wait and is_port_in_use(port):
        time.sleep(0.5)
        waited += 0.5
    
    # Extra safety wait
    time.sleep(0.5)
    
    project_path = os.path.join(UPLOADS_DIR, project_id)
    result = start_project(
        project_id,
        project_path,
        port,
        project['main_file'],
        project['project_type'],
        project.get('python_version', '3.11')
    )
    
    return result  # Return full result with port

def get_project_logs(project_id):
    log_file = os.path.join(LOGS_DIR, f"{project_id}.log")
    
    if not os.path.exists(log_file):
        return "No logs available"
    
    try:
        with open(log_file, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()
            return ''.join(lines[-500:])
    except Exception as e:
        return f"Error reading logs: {str(e)}"

def is_project_running(project_id):
    if project_id in running_processes:
        process = running_processes[project_id]['process']
        return process.poll() is None
    return False

def install_package_in_project(project_id, package):
    venv_path = os.path.join(VENVS_DIR, project_id)
    pip_path = os.path.join(venv_path, 'bin', 'pip')
    
    if not os.path.exists(pip_path):
        return {'success': False, 'output': 'Virtual environment not found'}
    
    package_name = package.split('==')[0].split('>=')[0].split('<=')[0].strip()
    
    try:
        check_result = subprocess.run(
            [pip_path, 'show', package_name],
            capture_output=True,
            text=True,
            timeout=30
        )
        if check_result.returncode == 0:
            version_line = [line for line in check_result.stdout.split('\n') if line.startswith('Version:')]
            version = version_line[0].split(':')[1].strip() if version_line else 'unknown'
            return {'success': True, 'output': f'"{package_name}" (v{version}) is already installed.'}
    except:
        pass
    
    try:
        result = subprocess.run(
            [pip_path, 'install', '--no-cache-dir', package],
            capture_output=True,
            text=True,
            timeout=120
        )
        
        if result.returncode == 0:
            return {'success': True, 'output': result.stdout}
        else:
            alt_package = package.replace("_", "-")
            if alt_package != package:
                result = subprocess.run(
                    [pip_path, 'install', '--no-cache-dir', alt_package],
                    capture_output=True,
                    text=True,
                    timeout=120
                )
            
            return {'success': result.returncode == 0, 'output': result.stdout + result.stderr}
            
    except Exception as e:
        return {'success': False, 'output': str(e)}


@app.route('/')
def index():
    if 'username' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        data = request.json
        username = data.get("username", "").strip()
        password = data.get("password", "").strip()
        
        users = load_users()
        is_valid = False
        if username in users:
            stored_pw = users[username]['password']
            if stored_pw.startswith('scrypt:') or stored_pw.startswith('pbkdf2:'):
                is_valid = check_password_hash(stored_pw, password)
            else:
                is_valid = (stored_pw == password)
        
        if is_valid:
            if check_user_expired(username):
                return jsonify({'success': False, 'message': 'Account expired'})
            
            # Check captcha
            user_captcha = data.get("captcha", "").strip()
            if user_captcha != session.get('captcha'):
                return jsonify({'success': False, 'message': 'Invalid captcha'})
            
            session['username'] = username
            session['role'] = users[username].get('role', 'user')
            users[username]['login_count'] = users[username].get('login_count', 0) + 1
            users[username]['last_login'] = datetime.now().isoformat()
            save_users(users)
            return jsonify({'success': True})
        
        return jsonify({'success': False, 'message': 'Invalid credentials'})
    
    captcha_text = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
    session['captcha'] = captcha_text
    return render_template('login.html', captcha=captcha_text)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/dashboard')
def dashboard():
    if 'username' not in session:
        return redirect(url_for('login'))
    
    if check_user_expired(session['username']):
        session.clear()
        return redirect(url_for('login'))
    
    users = load_users()
    user_data = users.get(session['username'], {})
    
    time_remaining = get_time_remaining(user_data.get('expiry'))
    limits = user_data.get('limits', {})
    project_count = get_user_project_count(session['username'])
    
    projects = load_projects()
    user_projects = {}
    for k, v in projects.items():
        if v['owner'] == session['username']:
            v['is_running'] = is_project_running(k)
            user_projects[k] = v
    
    system_resources = get_system_resources()
    announcements = load_announcements()
    
    # Get user tickets
    all_tickets = load_tickets()
    user_tickets = {tid: t for tid, t in all_tickets.items() if t['user'] == session['username']}
    
    return render_template('dashboard.html', 
                         projects=user_projects, 
                         username=session.get('username'),
                         role=session.get('role', 'user'),
                         time_remaining=time_remaining,
                         expiry=user_data.get('expiry'),
                         limits=limits,
                         project_count=project_count,
                         system_resources=system_resources,
                         created_by=user_data.get('created_by', 'Unknown'),
                         announcements=announcements,
                         tickets=user_tickets)

@app.route('/profile')
def profile():
    if 'username' not in session:
        return redirect(url_for('login'))
    
    users = load_users()
    user_data = users.get(session['username'], {})
    
    return render_template('profile.html', 
                         username=session['username'],
                         user_data=user_data,
                         role=session.get('role', 'user'))

@app.route('/api/profile/update', methods=['POST'])
def update_profile():
    if 'username' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    data = request.json
    username = session['username']
    
    users = load_users()
    if username not in users:
        return jsonify({'success': False, 'message': 'User not found'})
    
    if 'name' in data:
        users[username]['name'] = data['name']
    if 'bio' in data:
        users[username]['bio'] = data['bio']
    if 'profile_picture' in data:
        users[username]['profile_picture'] = data['profile_picture']
    
    # Allow H4RDIXX and D5M to change username and password
    if username in ['H4RDIXX', 'D5M']:
        if data.get('password'):
            users[username]['password'] = generate_password_hash(data['password'])
        if data.get('username') and data['username'] != username:
            new_username = data['username']
            if new_username in users:
                return jsonify({'success': False, 'message': 'Username already exists'})
            users[new_username] = users.pop(username)
            session['username'] = new_username
            username = new_username

    save_users(users)
    return jsonify({'success': True, 'message': 'Profile updated successfully'})

@app.route('/api/user_stats')
def user_stats():
    if 'username' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    users = load_users()
    user_data = users.get(session['username'], {})
    
    return jsonify({
        'success': True,
        'stats': {
            'time_remaining': get_time_remaining(user_data.get('expiry')),
            'project_count': get_user_project_count(session['username']),
            'limits': user_data.get('limits', {}),
            'system_resources': get_system_resources()
        }
    })

@app.route('/admin')
def admin_panel():
    if 'username' not in session or session.get('role') != 'admin':
        return redirect(url_for('dashboard'))
    
    users = load_users()
    projects = load_projects()
    tickets = load_tickets()
    announcements = load_announcements()
    return render_template('admin.html', users=users, projects=projects, tickets=tickets, announcements=announcements, username=session['username'])

@app.route('/api/project/<project_id>/files')
def list_project_files(project_id):
    if 'username' not in session: return jsonify({'success': False})
    project_path = os.path.join(UPLOADS_DIR, project_id)
    if not os.path.exists(project_path): return jsonify({'success': False, 'message': 'Project not found'})
    
    files = []
    for root, dirs, filenames in os.walk(project_path):
        dirs[:] = [d for d in dirs if d not in ['venv', '__pycache__', '.git', 'node_modules']]
        for f in filenames:
            rel_path = os.path.relpath(os.path.join(root, f), project_path)
            files.append(rel_path)
    return jsonify({'success': True, 'files': sorted(files)})

@app.route('/api/project/<project_id>/file_content')
def get_file_content(project_id):
    if 'username' not in session: return jsonify({'success': False})
    filepath = request.args.get('filepath')
    if not filepath: return jsonify({'success': False, 'message': 'No filepath provided'})
    
    project_path = os.path.join(UPLOADS_DIR, project_id)
    full_path = os.path.abspath(os.path.join(project_path, filepath))
    
    if not full_path.startswith(os.path.abspath(project_path)):
        return jsonify({'success': False, 'message': 'Access denied'})
        
    try:
        with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
            return jsonify({'success': True, 'content': f.read()})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/project/<project_id>/save_file', methods=['POST'])
def save_file_content(project_id):
    if 'username' not in session: return jsonify({'success': False})
    data = request.json
    filepath = data.get('filepath')
    content = data.get('content')
    
    project_path = os.path.join(UPLOADS_DIR, project_id)
    full_path = os.path.abspath(os.path.join(project_path, filepath))
    
    if not full_path.startswith(os.path.abspath(project_path)):
        return jsonify({'success': False, 'message': 'Access denied'})
        
    try:
        with open(full_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        # Auto-restart project if it was running
        if is_project_running(project_id):
            restart_project(project_id)
            return jsonify({'success': True, 'message': 'File saved and project restarted'})
            
        return jsonify({'success': True, 'message': 'File saved'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})
@app.route('/api/announcements', methods=['POST'])
def manage_announcements():
    if 'username' not in session or session.get('role') != 'admin':
        return jsonify({'success': False, 'message': 'Unauthorized'})
    data = request.json
    action = data.get('action')
    anns = load_announcements()
    if action == 'add':
        anns.append({'id': str(int(time.time())), 'text': data.get('text'), 'date': datetime.now().isoformat()})
    elif action == 'delete':
        anns = [a for a in anns if a['id'] != data.get('id')]
    save_announcements(anns)
    return jsonify({'success': True})

@app.route('/api/tickets', methods=['POST'])
def manage_tickets():
    if 'username' not in session: return jsonify({'success': False})
    data = request.json
    action = data.get('action')
    username = session['username']
    tickets = load_tickets()
    
    if action == 'create':
        tid = str(int(time.time()))
        tickets[tid] = {
            'user': username,
            'subject': data.get('subject'),
            'message': data.get('message'),
            'status': 'open',
            'created_at': datetime.now().isoformat(),
            'reply': None
        }
    elif action == 'delete':
        tid = data.get('id')
        if tid in tickets:
            # Check if user owns the ticket or is admin
            if tickets[tid]['user'] == username or session.get('role') == 'admin':
                del tickets[tid]
                
    save_tickets(tickets)
    return jsonify({'success': True})

@app.route('/api/create_user', methods=['POST'])
def create_user():
    if 'username' not in session or session.get('role') != 'admin':
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    data = request.json
    username = data.get('username')
    password = data.get('password')
    days = int(data.get('days', 30))
    max_projects = int(data.get('max_projects', 5))
    max_ram_mb = int(data.get('max_ram_mb', 512))
    max_cpu_percent = int(data.get('max_cpu_percent', 50))
    
    users = load_users()
    if username in users:
        return jsonify({'success': False, 'message': 'User already exists'})
    
    expiry = (datetime.now() + timedelta(days=days)).isoformat()
    users[username] = {
        'password': generate_password_hash(password),
        'raw_password': password,
        'role': 'user',
        'name': username,
        'bio': '',
        'profile_picture': '',
        'expiry': expiry,
        'created': datetime.now().isoformat(),
        'created_by': session['username'],
        'limits': {
            'max_projects': max_projects,
            'max_ram_mb': max_ram_mb,
            'max_cpu_percent': max_cpu_percent
        }
    }
    save_users(users)
    
    return jsonify({
        'success': True,
        'message': f'User {username} created',
        'user_info': {
            'username': username,
            'password': password,
            'days': days,
            'limits': users[username]['limits']
        }
    })

@app.route('/api/upload', methods=['POST'])
def upload_project():
    if 'username' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    limit_check = check_user_limits(session['username'])
    if not limit_check['allowed']:
        return jsonify({'success': False, 'message': limit_check['reason']})
    
    if 'file' not in request.files:
        return jsonify({'success': False, 'message': 'No file part'})
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'success': False, 'message': 'No selected file'})
    
    project_type = request.form.get('project_type', 'python')
    python_version = request.form.get('python_version', '3.11')
    
    if file and file.filename:
        project_id = generate_project_id()
        project_path = os.path.join(UPLOADS_DIR, project_id)
        os.makedirs(project_path, exist_ok=True)
        
        if file.filename.endswith('.zip'):
            zip_path = os.path.join(project_path, 'project.zip')
            file.save(zip_path)
            
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(project_path)
            
            os.remove(zip_path)
            
            items = os.listdir(project_path)
            items = [item for item in items if not item.startswith('.') and item != '__MACOSX']
            
            while True:
                items = os.listdir(project_path)
                items = [item for item in items if not item.startswith('.') and item != '__MACOSX']
                if len(items) == 1 and os.path.isdir(os.path.join(project_path, items[0])):
                    subdir = os.path.join(project_path, items[0])
                    for item in os.listdir(subdir):
                        src = os.path.join(subdir, item)
                        dest = os.path.join(project_path, item)
                        if os.path.exists(dest):
                            if os.path.isdir(dest): shutil.rmtree(dest)
                            else: os.remove(dest)
                        shutil.move(src, dest)
                    os.rmdir(subdir)
                else:
                    break
            
            branding_text = """
<!-- HOSTING BY SERVER HOSTING -->
<div id="hosting-branding" style="position: fixed; bottom: 15px; right: 15px; background: linear-gradient(135deg, #1a1a1a 0%, #333333 100%); color: white; padding: 6px 12px; border-radius: 20px; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; z-index: 9999; font-size: 11px; display: flex; align-items: center; box-shadow: 0 4px 15px rgba(0,0,0,0.4); border: 1px solid rgba(255,255,255,0.1); transition: all 0.3s ease; backdrop-filter: blur(5px);">
    <a href="https://d5m-hostingx.ddns.net" target="_blank" style="color: #00d2ff; text-decoration: none; font-weight: 600; display: flex; align-items: center; gap: 6px;">
        <span style="background: #00d2ff; width: 6px; height: 6px; border-radius: 50%; display: inline-block; box-shadow: 0 0 8px #00d2ff;"></span>
        HOSTING BY SERVER HOSTING
    </a>
    <div style="width: 1px; height: 12px; background: rgba(255,255,255,0.2); margin: 0 10px;"></div>
    <span onclick="document.getElementById('hosting-branding').style.opacity='0'; setTimeout(() => document.getElementById('hosting-branding').style.display='none', 300)" style="cursor: pointer; color: rgba(255,255,255,0.6); font-size: 14px; line-height: 1; transition: color 0.2s;">&times;</span>
</div>
<style>
    #hosting-branding:hover { transform: translateY(-2px); box-shadow: 0 6px 20px rgba(0,0,0,0.5); border-color: rgba(0,210,255,0.3); }
    #hosting-branding span:hover { color: #ff4b2b !important; }
</style>
"""
            for root, dirs, files in os.walk(project_path):
                for f in files:
                    if f.endswith('.html'):
                        html_path = os.path.join(root, f)
                        try:
                            with open(html_path, 'r', encoding='utf-8') as hf:
                                content = hf.read()
                            if "HOSTING BY SERVER HOSTING" not in content:
                                if "</body>" in content:
                                    content = content.replace("</body>", f"{branding_text}</body>")
                                else:
                                    content += branding_text
                                with open(html_path, 'w', encoding='utf-8') as hf:
                                    hf.write(content)
                        except:
                            pass
        else:
            if file.filename:
                file.save(os.path.join(project_path, file.filename))
        
        port = get_available_port()
        main_file = request.form.get('main_file', 'main.py')
        
        result = start_project(project_id, project_path, port, main_file, project_type, python_version)
        
        if result['success']:
            # Use the actual port returned (might be different if original was in use)
            actual_port = result.get('port', port)
            
            projects = load_projects()
            projects[project_id] = {
                'name': request.form.get('name', 'Untitled'),
                'owner': session['username'],
                'port': actual_port,  # Use actual port
                'pid': result.get('pid'),
                'created': datetime.now().isoformat(),
                'status': 'running',
                'main_file': main_file,
                'project_type': project_type,
                'python_version': python_version
            }
            save_projects(projects)
            return jsonify({'success': True, 'project_id': project_id, 'port': actual_port})
        else:
            shutil.rmtree(project_path)
            return jsonify({'success': False, 'message': result['error']})
            
    return jsonify({'success': False, 'message': 'Invalid file'})

@app.route('/api/project/<project_id>/action', methods=['POST'])
def project_control_action(project_id):
    if 'username' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    projects = load_projects()
    if project_id not in projects:
        return jsonify({'success': False, 'message': 'Project not found'})
    
    if projects[project_id]['owner'] != session['username'] and session.get('role') != 'admin':
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    action = request.json.get('action')
    
    if action == 'start':
        project_path = os.path.join(UPLOADS_DIR, project_id)
        result = start_project(
            project_id,
            project_path,
            projects[project_id]['port'],
            projects[project_id]['main_file'],
            projects[project_id]['project_type'],
            projects[project_id].get('python_version', '3.11')
        )
        if result['success']:
            # Update port if it changed
            actual_port = result.get('port', projects[project_id]['port'])
            projects[project_id]['status'] = 'running'
            projects[project_id]['pid'] = result.get('pid')
            projects[project_id]['port'] = actual_port
            save_projects(projects)
            return jsonify({'success': True, 'port': actual_port})
        return jsonify({'success': False, 'message': result.get('error', 'Failed to start')})
        
    elif action == 'stop':
        if stop_project(project_id):
            projects[project_id]['status'] = 'stopped'
            save_projects(projects)
            return jsonify({'success': True})
        return jsonify({'success': False, 'message': 'Failed to stop'})
        
    elif action == 'restart':
        result = restart_project(project_id)
        if result.get('success'):
            projects = load_projects()
            actual_port = result.get('port', projects[project_id]['port'])
            projects[project_id]['status'] = 'running'
            projects[project_id]['port'] = actual_port
            save_projects(projects)
            return jsonify({'success': True, 'port': actual_port})
        return jsonify({'success': False, 'message': result.get('error', 'Failed to restart')})
        
    elif action == 'delete':
        stop_project(project_id)
        project_path = os.path.join(UPLOADS_DIR, project_id)
        venv_path = os.path.join(VENVS_DIR, project_id)
        log_file = os.path.join(LOGS_DIR, f"{project_id}.log")
        
        if os.path.exists(project_path):
            shutil.rmtree(project_path)
        if os.path.exists(venv_path):
            shutil.rmtree(venv_path)
        if os.path.exists(log_file):
            os.remove(log_file)
        
        del projects[project_id]
        save_projects(projects)
        return jsonify({'success': True})
            
    return jsonify({'success': False, 'message': 'Unknown action'})

@app.route('/api/project/<project_id>/logs')
def project_logs(project_id):
    if 'username' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    projects = load_projects()
    if project_id not in projects:
        return jsonify({'success': False, 'message': 'Project not found'})
    
    if projects[project_id]['owner'] != session['username'] and session.get('role') != 'admin':
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    logs = get_project_logs(project_id)
    return jsonify({'success': True, 'logs': logs})

@app.route('/api/project/<project_id>/install_package', methods=['POST'])
def project_install(project_id):
    if 'username' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    projects = load_projects()
    if project_id not in projects:
        return jsonify({'success': False, 'message': 'Project not found'})
    
    package = request.json.get('package')
    result = install_package_in_project(project_id, package)
    return jsonify(result)

@app.route('/api/project/<project_id>/files')
def project_files(project_id):
    if 'username' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    projects = load_projects()
    if project_id not in projects:
        return jsonify({'success': False, 'message': 'Project not found'})
    
    if projects[project_id]['owner'] != session['username'] and session.get('role') != 'admin':
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    project_path = os.path.join(UPLOADS_DIR, project_id)
    if not os.path.exists(project_path):
        return jsonify({'success': False, 'message': 'Project directory not found'})
    
    files = []
    for root, dirs, filenames in os.walk(project_path):
        dirs[:] = [d for d in dirs if d not in ['venv', '__pycache__', '.git']]
        for filename in filenames:
            rel_path = os.path.relpath(os.path.join(root, filename), project_path)
            if not rel_path.startswith('.'):
                files.append(rel_path)
    
    return jsonify({'success': True, 'files': sorted(files)})

@app.route('/api/project/<project_id>/file_content')
def project_file_content(project_id):
    if 'username' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    projects = load_projects()
    if project_id not in projects:
        return jsonify({'success': False, 'message': 'Project not found'})
    
    if projects[project_id]['owner'] != session['username'] and session.get('role') != 'admin':
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    filepath = request.args.get('filepath')
    if not filepath:
        return jsonify({'success': False, 'message': 'No filepath provided'})
    
    project_path = os.path.join(UPLOADS_DIR, project_id)
    full_path = os.path.abspath(os.path.join(project_path, filepath))
    if not full_path.startswith(os.path.abspath(project_path)):
        return jsonify({'success': False, 'message': 'Access denied'})
    
    if not os.path.exists(full_path):
        return jsonify({'success': False, 'message': 'File not found'})
    
    try:
        with open(full_path, 'r', encoding='utf-8') as f:
            content = f.read()
        return jsonify({'success': True, 'content': content})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/project/<project_id>/save_file', methods=['POST'])
def project_save_file(project_id):
    if 'username' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    projects = load_projects()
    if project_id not in projects:
        return jsonify({'success': False, 'message': 'Project not found'})
    
    if projects[project_id]['owner'] != session['username'] and session.get('role') != 'admin':
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    data = request.json
    filepath = data.get('filepath')
    content = data.get('content', '')
    
    if not filepath:
        return jsonify({'success': False, 'message': 'No filepath provided'})
    
    project_path = os.path.join(UPLOADS_DIR, project_id)
    full_path = os.path.abspath(os.path.join(project_path, filepath))
    if not full_path.startswith(os.path.abspath(project_path)):
        return jsonify({'success': False, 'message': 'Access denied'})
    
    try:
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        restart_project(project_id)
        
        return jsonify({'success': True, 'message': 'File saved and project restarted'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/project/<project_id>/install_packages_bulk', methods=['POST'])
def project_install_bulk(project_id):
    if 'username' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    projects = load_projects()
    if project_id not in projects:
        return jsonify({'success': False, 'message': 'Project not found'})
    
    data = request.json
    packages = data.get('packages', [])
    
    results = []
    all_success = True
    for package in packages:
        res = install_package_in_project(project_id, package)
        results.append({
            'package': package,
            'success': res['success'],
            'output': res['output']
        })
        if not res['success']:
            all_success = False
            
    return jsonify({
        'success': all_success, 
        'message': 'Bulk installation completed', 
        'results': results
    })

@app.route('/api/delete_user', methods=['POST'])
def delete_user():
    if 'username' not in session or session.get('role') != 'admin':
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    data = request.json
    username = data.get('username')
    
    if username in ['admin', 'D5M', 'H4RDIXX']:
        return jsonify({'success': False, 'message': 'Cannot delete this user'})
    
    users = load_users()
    if username not in users:
        return jsonify({'success': False, 'message': 'User not found'})
    
    projects = load_projects()
    user_projects = [pid for pid, p in projects.items() if p['owner'] == username]
    
    for project_id in user_projects:
        stop_project(project_id)
        project_path = os.path.join(UPLOADS_DIR, project_id)
        venv_path = os.path.join(VENVS_DIR, project_id)
        log_file = os.path.join(LOGS_DIR, f"{project_id}.log")
        
        if os.path.exists(project_path):
            shutil.rmtree(project_path)
        if os.path.exists(venv_path):
            shutil.rmtree(venv_path)
        if os.path.exists(log_file):
            os.remove(log_file)
        
        del projects[project_id]
    
    save_projects(projects)
    
    del users[username]
    save_users(users)
    
    return jsonify({'success': True, 'message': f'User {username} deleted'})

@app.route('/api/user_details/<username>')
def user_details(username):
    if 'username' not in session or session.get('role') != 'admin':
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    users = load_users()
    if username not in users:
        return jsonify({'success': False, 'message': 'User not found'})
    
    user = users[username]
    projects = load_projects()
    user_projects = {pid: p for pid, p in projects.items() if p['owner'] == username}
    
    files_info = {}
    for pid in user_projects:
        project_path = os.path.join(UPLOADS_DIR, pid)
        if os.path.exists(project_path):
            files_info[pid] = []
            for root, dirs, files in os.walk(project_path):
                dirs[:] = [d for d in dirs if d not in ['venv', '__pycache__', '.git']]
                for f in files:
                    rel_path = os.path.relpath(os.path.join(root, f), project_path)
                    files_info[pid].append(rel_path)
    
    return jsonify({
        'success': True,
        'details': {
            'username': username,
            'password': user.get('raw_password', '***'),
            'role': user.get('role'),
            'expiry': user.get('expiry'),
            'created': user.get('created'),
            'created_by': user.get('created_by'),
            'limits': user.get('limits', {}),
            'login_count': user.get('login_count', 0),
            'last_login': user.get('last_login'),
            'time_remaining': get_time_remaining(user.get('expiry')),
            'projects': user_projects,
            'files': files_info
        }
    })

@app.route('/api/download/<project_id>')
def download_project(project_id):
    if 'username' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    projects = load_projects()
    if project_id not in projects:
        return jsonify({'success': False, 'message': 'Project not found'})
    
    if projects[project_id]['owner'] != session['username'] and session.get('role') != 'admin':
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    project_path = os.path.join(UPLOADS_DIR, project_id)
    if not os.path.exists(project_path):
        return jsonify({'success': False, 'message': 'Project directory not found'})
    
    memory_file = io.BytesIO()
    with zipfile.ZipFile(memory_file, 'w', zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(project_path):
            dirs[:] = [d for d in dirs if d not in ['venv', '__pycache__', '.git']]
            for file in files:
                file_path = os.path.join(root, file)
                arcname = os.path.relpath(file_path, project_path)
                zf.write(file_path, arcname)
    
    memory_file.seek(0)
    return send_file(
        memory_file,
        mimetype='application/zip',
        as_attachment=True,
        download_name=f'{projects[project_id]["name"]}.zip'
    )

@app.errorhandler(404)
def not_found(error):
    return jsonify({'success': False, 'message': 'Endpoint not found'}), 404

@app.errorhandler(500)
def internal_error(error):
    return jsonify({'success': False, 'message': 'Internal server error', 'error': str(error)}), 500

@app.errorhandler(Exception)
def handle_exception(e):
    print(f"Unhandled exception: {str(e)}")
    return jsonify({'success': False, 'message': 'An error occurred', 'error': str(e)}), 500

if __name__ == '__main__':
    # Start cleanup thread
    def periodic_cleanup():
        while True:
            time.sleep(300)  # Every 5 minutes
            cleaned = cleanup_zombie_processes()
            if cleaned > 0:
                print(f"[CLEANUP] Removed {cleaned} zombie processes")
    
    cleanup_thread = threading.Thread(target=periodic_cleanup, daemon=True)
    cleanup_thread.start()
    
    print("=" * 60)
    print("🚀 HOSTING SERVER PLATFORM")
    print("=" * 60)
    print(f"📂 Data Directory: {DATA_DIR}")
    print(f"📦 Uploads Directory: {UPLOADS_DIR}")
    print(f"🐍 Virtual Envs: {VENVS_DIR}")
    print(f"📜 Logs Directory: {LOGS_DIR}")
    print("=" * 60)
    print("🌐 Server starting on http://0.0.0.0:5000")
    print("=" * 60)
    
    # Run app
    try:
        app.run(host='0.0.0.0', port=5000, debug=True, threaded=True)
    except KeyboardInterrupt:
        print("\n\n🛑 Shutting down...")
        # Stop all running projects
        for project_id in list(running_processes.keys()):
            stop_project(project_id)
        print("✅ All projects stopped. Goodbye!")
