import os
import sys
import subprocess
import time
import datetime
from pathlib import Path
import shutil
import socket

# --- Configuration ---
SERVER_IP = "39.97.58.220"
SERVER_USER = "root"
SSH_KEY_PATH = os.path.expanduser("~/.ssh/mbrb-60-202603.pem")
REMOTE_PATH = "/opt/AgentMate"
BACKUP_DIR = "/opt/AgentMate_backups"
PROJECT_NAME = "agentmate"

def get_physical_ip():
    """Detect local physical IP to bypass Clash Fake-IP routing."""
    try:
        hostname = socket.gethostname()
        ips = socket.gethostbyname_ex(hostname)[2]
        for ip in ips:
            if ip.startswith("192.168."):
                print(f"ℹ️  Detected physical IP for binding: {ip}")
                return ip
        # Fallback using connection test
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        print(f"ℹ️  Detected active IP for binding: {ip}")
        return ip
    except Exception as e:
        print(f"⚠️  Could not detect local IP, defaulting to 192.168.6.210: {e}")
        return "192.168.6.210"

BIND_IP = get_physical_ip()

# Set project root (where the script is located)
PROJECT_ROOT = Path(__file__).parent.absolute()
os.chdir(PROJECT_ROOT)

def run_local(cmd, check=True):
    """Execute a local shell command."""
    print(f"🚀 Local: {cmd}")
    try:
        result = subprocess.run(cmd, shell=True, check=check, capture_output=True, text=True, encoding='utf-8', errors='ignore')
        return True, result.stdout
    except subprocess.CalledProcessError as e:
        print(f"❌ Local command failed: {e.stderr}")
        return False, e.stderr

def run_remote(cmd):
    """Execute a command on the remote server via SSH private key."""
    ssh_args = [
        "ssh", "-b", BIND_IP, "-i", SSH_KEY_PATH, "-p", "22",
        "-o", "StrictHostKeyChecking=no",
        "-o", "ServerAliveInterval=30",
        "-o", "ServerAliveCountMax=10",
        "-o", "TCPKeepAlive=yes",
        f"{SERVER_USER}@{SERVER_IP}",
        cmd
    ]
    print(f"🌐 Remote: {cmd}")
    result = subprocess.run(ssh_args, capture_output=True, text=True, encoding='utf-8')
    if result.returncode != 0:
        print(f"⚠️  Remote command returned non-zero ({result.returncode}): {result.stderr}")
    return result.returncode == 0, result.stdout, result.stderr

def upload_file(local_path, remote_path):
    """Upload a file to the remote server via scp with SSH private key."""
    # -i {SSH_KEY_PATH} tells scp to use the private key
    scp_cmd = (f"scp -B -o BindAddress={BIND_IP} -i {SSH_KEY_PATH} -P 22 -o StrictHostKeyChecking=no -o ServerAliveInterval=30 "
               f"-o ServerAliveCountMax=10 -o TCPKeepAlive=yes {local_path} {SERVER_USER}@{SERVER_IP}:{remote_path}")
    print(f"📤 Uploading {local_path}...")
    result = subprocess.run(scp_cmd, shell=True, capture_output=True, text=True, encoding='utf-8')
    if result.returncode != 0:
        print(f"❌ Upload failed: {result.stderr}")
        return False
    return True

def build_frontend():
    print("\n🔨 Building frontend locally...")
    success, output = run_local("npm.cmd run build")
    if not success:
        print("❌ Frontend build failed.")
        return None
    if not os.path.exists("dist"):
        print("❌ 'dist' folder not found after build.")
        return None
    
    print("\n📦 Packaging dist folder...")
    dist_zip = "dist_release.zip"
    shutil.make_archive(dist_zip.replace('.zip', ''), 'zip', "dist")
    return dist_zip

def package_project():
    """Run the existing packaging script."""
    print("\n📦 Packaging project...")
    success, output = run_local(f'"{sys.executable}" -X utf8 package_project.py')
    if not success:
        return None
    
    # Extract filename from output or find latest zip
    # package_project.py output: "📦 输出文件名: AgentMate_Release_20260331_XXXXXX.zip"
    for line in output.split('\n'):
        if "输出文件名:" in line:
            return line.split("输出文件名:")[1].strip()
    
    # Fallback: find latest zip in directory
    zips = list(Path('.').glob('AgentMate_Release_*.zip'))
    if not zips:
        return None
    return sorted(zips, key=os.path.getmtime)[-1].name

def main():
    print("="*60)
    print("AgentMate Production Update & Verification Tool")
    print("="*60)

    # 1. Build and Package Frontend
    dist_zip = build_frontend()
    if not dist_zip:
        print("❌ Failed to build/package frontend.")
        sys.exit(1)
    print(f"✅ Packaged frontend: {dist_zip}")

    # 2. Package Backend Project
    zip_file = package_project()
    if not zip_file:
        print("❌ Failed to package project.")
        sys.exit(1)
    print(f"✅ Packaged backend: {zip_file}")

    # 3. Remote Backup & Rotation
    print("\n🕒 Creating remote backup and rotating...")
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = f"{BACKUP_DIR}/AgentMate_v_{timestamp}"
    
    backup_script = f"""
    mkdir -p {BACKUP_DIR}
    if [ -d {REMOTE_PATH} ]; then
        echo "Backing up current version to {backup_path}..."
        cp -r {REMOTE_PATH} {backup_path}
    fi
    echo "Rotating backups - keeping only 3 newest..."
    ls -dt {BACKUP_DIR}/AgentMate_v_* | tail -n +4 | xargs -r rm -rf
    """
    success, out, err = run_remote(backup_script)
    if not success:
        print(f"❌ Backup/Rotation failed: {err}")
    else:
        print("✅ Backup and rotation complete.")
        print(out)
    time.sleep(5)
    
    # 4. Upload Zips
    remote_zip = f"/tmp/{zip_file}"
    remote_dist_zip = f"/tmp/{dist_zip}"
    if not upload_file(zip_file, remote_zip):
        sys.exit(1)
    if not upload_file(dist_zip, remote_dist_zip):
        sys.exit(1)
    print("✅ Uploads successful.")
    time.sleep(5)
    
    # 5. Deploy on Server
    print("\n🚀 Deploying updates on server...")
    deploy_script = f"""
    mkdir -p {REMOTE_PATH}
    
    echo "Unzipping backend..."
    unzip -o -q {remote_zip} -d {REMOTE_PATH}
    
    echo "Unzipping frontend (dist)..."
    rm -rf {REMOTE_PATH}/dist
    mkdir -p {REMOTE_PATH}/dist
    unzip -o -q {remote_dist_zip} -d {REMOTE_PATH}/dist
    
    cd {REMOTE_PATH}
    
    echo "Updating backend dependencies..."
    if [ -d ".venv" ]; then
        .venv/bin/pip install -r backend/requirements.txt
    else
        python3 -m venv .venv
        .venv/bin/pip install --upgrade pip
        .venv/bin/pip install -r backend/requirements.txt mysql-connector-python uvicorn gunicorn email-validator
    fi
    
    echo "Running database migrations..."
    cd backend
    if [ -x "../.venv/bin/alembic" ]; then
        ../.venv/bin/alembic upgrade head
    else
        ../.venv/bin/python -m alembic upgrade head
    fi
    cd ..
    
    echo "Checking Nginx configuration..."
    DIST_PATH="{REMOTE_PATH}/dist"
    LIVE2D_PATH="{REMOTE_PATH}/live2dModel"
    sed -e "s|/var/www/agentmate/dist/|$DIST_PATH/|g" -e "s|/LIVE2D_MODEL_PATH/|$LIVE2D_PATH/|g" doc/nginx_agentmate.conf > tmp_nginx.conf
    sed -i 's/server_name www.neosoul.me localhost;/server_name www.neosoul.me vultr localhost;/g' tmp_nginx.conf
    sed -i 's/server_name www.neosoul.me;/server_name www.neosoul.me vultr;/g' tmp_nginx.conf

    if cmp -s tmp_nginx.conf /etc/nginx/sites-available/{PROJECT_NAME}; then
        echo "✅ Nginx config unchanged."
    else
        echo "🔄 Nginx config changed. Updating and reloading..."
        cp tmp_nginx.conf /etc/nginx/sites-available/{PROJECT_NAME}
        ln -sf /etc/nginx/sites-available/{PROJECT_NAME} /etc/nginx/sites-enabled/
        systemctl reload nginx
    fi
    rm tmp_nginx.conf
    
    echo "Restarting AgentMate backend service..."
    systemctl daemon-reload
    systemctl restart {PROJECT_NAME}
    
    rm {remote_zip} {remote_dist_zip}
    """
    success, out, err = run_remote(deploy_script)
    if not success:
        print(f"❌ Deployment failed: {err}")
        sys.exit(1)
    print("✅ Remote deployment successful.")
    print(out)

    # 6. Verification
    print("\n🔍 Running core functionality verification...")
    # Run the local verification script against the production URL
    verify_script = "scripts/deploy/verify_prod_deploy.py"
    if os.path.exists(verify_script):
        print("Executing local verification script...")
        # Don't check for return code strictly, capture all output
        success, output = run_local(f'"{sys.executable}" -X utf8 {verify_script}', check=False)
        print(output)
        if "ALL CORE FUNCTIONS" in output and "VERIFIED SUCCESSFULLY" in output:
            print("\n🎉 UPDATE AND VERIFICATION SUCCESSFUL!")
        else:
            print("\n⚠️  Update successful, but verification failed. Please check manually.")
    else:
        print(f"⚠️  Verification script {verify_script} not found.")

    # Cleanup local zip
    # os.remove(zip_file)
    print(f"\nDone. Local release files kept: {zip_file}, {dist_zip}")

if __name__ == "__main__":
    main()
