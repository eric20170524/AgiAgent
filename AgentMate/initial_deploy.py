import os
import sys
import subprocess
import platform
import venv
import getpass
import time
import shutil
import logging
from pathlib import Path

# --- Constants & Configuration ---
PROJECT_NAME = "agentmate"
BACKEND_PORT = 18001
FRONTEND_BASE = "/agentMate/"
LOG_FILE = "deploy.log"

# --- Logging Setup ---
# Configure logging to both file and console
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE, encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

def print_step(msg):
    logger.info(f"\n\033[1;36m==>\033[0m \033[1m{msg}\033[0m")

def print_success(msg):
    logger.info(f"\033[1;32m[SUCCESS]\033[0m {msg}")

def print_error(msg):
    logger.error(f"\033[1;31m[ERROR]\033[0m {msg}")
    sys.exit(1)

def print_warning(msg):
    logger.warning(f"\033[1;33m[WARNING]\033[0m {msg}")

def run_cmd(cmd, cwd=None, shell=False, env=None, capture_output=False, sudo=False):
    """Run a shell command and return its success status."""
    if sudo and platform.system() != "Windows":
        if isinstance(cmd, list):
            cmd = ["sudo"] + cmd
        else:
            cmd = f"sudo {cmd}"

    if isinstance(cmd, str) and not shell and platform.system() != "Windows":
        import shlex
        cmd = shlex.split(cmd)
        
    try:
        result = subprocess.run(
            cmd, 
            cwd=cwd, 
            shell=shell, 
            check=True, 
            env=env, 
            capture_output=capture_output,
            text=True if capture_output else False
        )
        return True, result.stdout if capture_output else None
    except subprocess.CalledProcessError as e:
        logger.debug(f"Command execution failed: {e}")
        return False, e.stderr if capture_output else None

def is_ubuntu():
    if platform.system() != "Linux":
        return False
    try:
        with open("/etc/os-release", "r") as f:
            return "ubuntu" in f.read().lower()
    except:
        return False

def install_system_deps():
    if not is_ubuntu():
        print_warning("Not an Ubuntu system. Skipping automatic system dependency installation.")
        return

    print_step("Checking and installing system dependencies (Ubuntu)")
    
    # Check what's missing to avoid unnecessary apt calls
    deps = {
        "nginx": "nginx",
        "mysql": "mysql-server",
        "pip3": "python3-pip",
        "python3-venv": "python3-venv",
        "node": "nodejs",
        "npm": "npm",
        "curl": "curl"
    }
    
    missing = []
    for cmd, pkg in deps.items():
        success, _ = run_cmd(["which", cmd], capture_output=True)
        if not success:
            missing.append(pkg)
    
    if not missing:
        print_success("All system dependencies are already installed.")
        return

    logger.info(f"Missing dependencies: {', '.join(missing)}")
    run_cmd("apt-get update", sudo=True)
    run_cmd(f"apt-get install -y {' '.join(missing)}", sudo=True)
    print_success("System dependencies installed.")

def setup_python_env():
    print_step("Setting up Python Virtual Environment")
    venv_dir = ".venv"
    
    if os.path.exists(venv_dir):
        print_success("Virtual environment already exists.")
    else:
        logger.info(f"Creating virtual environment in {venv_dir}...")
        venv.create(venv_dir, with_pip=True)
        print_success("Virtual environment created.")
    
    if platform.system() == "Windows":
        pip_exe = os.path.join(venv_dir, "Scripts", "pip.exe")
        python_exe = os.path.join(venv_dir, "Scripts", "python.exe")
    else:
        pip_exe = os.path.join(venv_dir, "bin", "pip")
        python_exe = os.path.join(venv_dir, "bin", "python")
        
    logger.info("Updating dependencies in virtual environment...")
    run_cmd([python_exe, "-m", "pip", "install", "--upgrade", "pip"])
    
    req_file = os.path.join("backend", "requirements.txt")
    if os.path.exists(req_file):
        # We run install anyway, pip is efficient at skipping already satisfied deps
        run_cmd([pip_exe, "install", "-r", req_file])
        run_cmd([pip_exe, "install", "mysql-connector-python", "uvicorn", "gunicorn", "email-validator"])
        print_success("Backend dependencies updated/verified.")
    
    return python_exe

def setup_node_env():
    print_step("Setting up Node Environment")
    npm_cmd = "npm.cmd" if platform.system() == "Windows" else "npm"
    
    if os.path.exists("node_modules"):
        print_success("node_modules already exists. Skipping 'npm install'. (Delete node_modules to force reinstall)")
        return

    if os.path.exists("package.json"):
        logger.info("Installing frontend dependencies...")
        run_cmd([npm_cmd, "install"], shell=platform.system() == "Windows")
        print_success("Frontend dependencies installed.")

def setup_env_files():
    print_step("Configuring Environment Variables")
    backend_env = os.path.join("backend", ".env")
    if not os.path.exists(backend_env):
        with open(backend_env, "w") as f:
            f.write("MQTT_BROKER=www.neosoul.me\n")
            f.write("MQTT_PORT=1883\n")
            f.write(f"PORT={BACKEND_PORT}\n")
        print_success(f"Created {backend_env}")
    else:
        print_success(f"{backend_env} already exists.")

def setup_database():
    print_step("Setting up MySQL Database")
    
    backend_env = os.path.join("backend", ".env")
    backend_python = os.path.join(".venv", "bin", "python") if not platform.system() == "Windows" else os.path.join(".venv", "Scripts", "python.exe")
    
    # 1. Check if we already have a working connection
    if os.path.exists(backend_env):
        with open(backend_env, "r") as f:
            content = f.read()
        if "DATABASE_URL=" in content:
            logger.info("DATABASE_URL found in .env, testing connection...")
            test_script = "tmp_conn_test.py"
            with open(test_script, "w") as f:
                f.write(f"""
import os
from dotenv import load_dotenv
import mysql.connector
load_dotenv('{backend_env}')
db_url = os.getenv('DATABASE_URL')
if not db_url: exit(1)
# Simple parser for mysql+mysqlconnector://user:pass@host:port/db
try:
    clean_url = db_url.split('://')[1]
    auth, rest = clean_url.split('@')
    user, password = auth.split(':')
    host_port, db = rest.split('/')
    host, port = host_port.split(':')
    conn = mysql.connector.connect(host=host, port=port, user=user, password=password, database=db)
    conn.close()
    print("OK")
except: exit(1)
""")
            success, output = run_cmd([backend_python, test_script], capture_output=True)
            if os.path.exists(test_script): os.remove(test_script)
            if success and "OK" in output:
                print_success("Database connection is already configured and working.")
                # Still run migrations just in case
                alembic_path = os.path.abspath(os.path.join(".venv", "bin", "alembic") if platform.system() != "Windows" else os.path.join(".venv", "Scripts", "alembic.exe"))
                if os.path.exists(alembic_path):
                    run_cmd([alembic_path, "upgrade", "head"], cwd="backend")
                else:
                    run_cmd([backend_python, "-m", "alembic", "upgrade", "head"], cwd="backend")
                return

    # 2. Try default credentials
    def_host, def_port, def_user, def_pass, def_db = "127.0.0.1", "3306", "root", "Weixi_2026-03", "agentmate"
    logger.info(f"Attempting connection with default credentials ({def_user})...")
    
    test_db_script = "tmp_db_setup.py"
    with open(test_db_script, "w") as f:
        f.write(f"""
import mysql.connector
try:
    conn = mysql.connector.connect(host='{def_host}', port='{def_port}', user='{def_user}', password='{def_pass}')
    cursor = conn.cursor()
    cursor.execute("CREATE DATABASE IF NOT EXISTS {def_db} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;")
    print("DB_OK")
    conn.close()
except Exception as e:
    print(f"FAILED: {{e}}")
""")
    
    success, output = run_cmd([backend_python, test_db_script], capture_output=True)
    
    if success and "DB_OK" in output:
        host, port, user, password, db_name = def_host, def_port, def_user, def_pass, def_db
        print_success("Connected using default credentials.")
    else:
        logger.warning(f"Default credentials failed. Please enter manually.")
        host = input(f"MySQL Host [{def_host}]: ").strip() or def_host
        port = input(f"MySQL Port [{def_port}]: ").strip() or def_port
        user = input(f"MySQL User [{def_user}]: ").strip() or def_user
        password = getpass.getpass("MySQL Password: ")
        db_name = input(f"Database Name [{def_db}]: ").strip() or def_db

    if os.path.exists(test_db_script): os.remove(test_db_script)

    # 3. Save and Migrate
    db_url = f"DATABASE_URL=mysql+mysqlconnector://{user}:{password}@{host}:{port}/{db_name}"
    with open(backend_env, "a") as f:
        f.write(f"\n{db_url}\n")
    
    print_step("Running Alembic migrations...")
    alembic_exe = os.path.abspath(os.path.join(".venv", "bin", "alembic") if platform.system() != "Windows" else os.path.join(".venv", "Scripts", "alembic.exe"))
    if not os.path.exists(alembic_exe):
        logger.error(f"Alembic executable not found at {alembic_exe}")
        # Try to run it via python -m alembic as a fallback
        run_cmd([backend_python, "-m", "alembic", "upgrade", "head"], cwd="backend")
    else:
        run_cmd([alembic_exe, "upgrade", "head"], cwd="backend")
    print_success("Database schema updated.")

def build_frontend():
    print_step("Building Frontend")
    if os.path.exists("dist"):
        if input("Found existing 'dist' folder. Rebuild? (y/n) [n]: ").lower() not in ['y', 'yes']:
            print_success("Skipping frontend build.")
            return

    npm_cmd = "npm.cmd" if platform.system() == "Windows" else "npm"
    run_cmd([npm_cmd, "run", "build"], shell=platform.system() == "Windows")
    if os.path.exists("dist"):
        print_success("Frontend build complete.")

def setup_nginx():
    if not is_ubuntu(): return

    print_step("Configuring Nginx")
    conf_dest = f"/etc/nginx/sites-available/{PROJECT_NAME}"
    
    if os.path.exists(conf_dest):
        print_success(f"Nginx configuration {conf_dest} already exists.")
        if input("Overwrite existing Nginx config? (y/n) [n]: ").lower() not in ['y', 'yes']:
            return

    dist_path = os.path.join(os.getcwd(), "dist")
    live2d_path = os.path.join(os.getcwd(), "live2dModel")
    conf_src = os.path.join("doc", "nginx_agentmate.conf")
    
    if not os.path.exists(conf_src):
        print_warning(f"Nginx template not found at {conf_src}.")
        return

    with open(conf_src, "r") as f:
        content = f.read()
        content = content.replace("/var/www/agentmate/dist/", f"{dist_path}/")
        content = content.replace("/LIVE2D_MODEL_PATH/", f"{live2d_path}/")
    
    tmp_conf = "tmp_nginx.conf"
    with open(tmp_conf, "w") as f:
        f.write(content)
    
    run_cmd(f"cp {tmp_conf} {conf_dest}", sudo=True)
    run_cmd(f"ln -sf {conf_dest} /etc/nginx/sites-enabled/", sudo=True)
    os.remove(tmp_conf)
    
    if run_cmd("nginx -t", sudo=True)[0]:
        run_cmd("systemctl reload nginx", sudo=True)
        print_success("Nginx configured and reloaded.")

def setup_systemd():
    if not is_ubuntu(): return

    print_step("Configuring Systemd Service")
    service_file = f"/etc/systemd/system/{PROJECT_NAME}.service"
    if os.path.exists(service_file):
        print_success(f"Systemd service {PROJECT_NAME} already exists.")
        if input("Restart/Refresh existing service? (y/n) [y]: ").lower() in ['n', 'no']:
            return

    user = getpass.getuser()
    working_dir = os.path.join(os.getcwd(), "backend")
    python_path = os.path.join(os.getcwd(), ".venv", "bin", "python")
    
    service_content = f"""[Unit]
Description=AgentMate Backend Service
After=network.target mysql.service

[Service]
User={user}
WorkingDirectory={working_dir}
ExecStart={python_path} main.py
Restart=always
RestartSec=5
Environment=PYTHONPATH={working_dir}

[Install]
WantedBy=multi-user.target
"""
    tmp_service = "tmp_agentmate.service"
    with open(tmp_service, "w") as f:
        f.write(service_content)
        
    run_cmd(f"cp {tmp_service} {service_file}", sudo=True)
    run_cmd("systemctl daemon-reload", sudo=True)
    run_cmd(f"systemctl enable {PROJECT_NAME}", sudo=True)
    run_cmd(f"systemctl restart {PROJECT_NAME}", sudo=True)
    os.remove(tmp_service)
    print_success(f"Systemd service {PROJECT_NAME} is active.")

def main():
    logger.info("="*50)
    logger.info("  AgentMate Idempotent Deploy Script")
    logger.info("="*50)
    
    if not os.path.exists("backend/main.py"):
        print_error("Please run this script from the AgentMate root directory.")

    install_system_deps()
    setup_python_env()
    setup_node_env()
    setup_env_files()
    
    if input("\nSetup/Check MySQL database? (y/n) [y]: ").lower() in ['y', 'yes', '']:
        setup_database()
    
    build_frontend()
    
    if is_ubuntu():
        if input("\nConfigure Nginx & Systemd for Production? (y/n) [y]: ").lower() in ['y', 'yes', '']:
            setup_nginx()
            setup_systemd()
            print_success(f"\nDeployment step complete! Logs saved to {LOG_FILE}")
    else:
        print_step("Setup Complete (Dev Mode)")

if __name__ == "__main__":
    main()
