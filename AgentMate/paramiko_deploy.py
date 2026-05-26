import paramiko
import os
import sys

import glob

SERVER_IP = "66.42.50.92"
SERVER_USER = "root"
PORT = 22
SSH_KEY_PATH = os.path.join(os.path.dirname(__file__), "doc/SSHKey/id_ed25519")

# Find the most recently created zip file in the current directory matching 'AgentMate_Release_*.zip'
zip_files = glob.glob(os.path.join(os.path.dirname(__file__), "AgentMate_Release_*.zip"))
if not zip_files:
    print("No zip file found!")
    sys.exit(1)
ZIP_FILE = max(zip_files, key=os.path.getctime)
print(f"Selected zip file: {ZIP_FILE}")

REMOTE_ZIP = "/opt/AgentMate_latest.zip"
REMOTE_PATH = "/opt/AgentMate"

def deploy():
    print(f"Connecting to {SERVER_IP}:{PORT} as {SERVER_USER} using {SSH_KEY_PATH}...")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        ssh.connect(SERVER_IP, port=PORT, username=SERVER_USER, key_filename=SSH_KEY_PATH)
        
        print(f"Uploading {ZIP_FILE} to {REMOTE_ZIP}...")
        sftp = ssh.open_sftp()
        sftp.put(ZIP_FILE, REMOTE_ZIP)
        sftp.close()
        
        commands = [
            f"mkdir -p /opt/AgentMate_backups",
            f"cp -r {REMOTE_PATH} /opt/AgentMate_backups/AgentMate_v_$(date +%Y%m%d_%H%M%S) || true",
            f"mkdir -p {REMOTE_PATH}",
            f"cd /opt && unzip -o -q AgentMate_latest.zip -d AgentMate",
            # We use sed to add the server's public IP if it's known, but let's stick to vultr or the IP we found.
            # 66.42.50.92 was in the previous script. I'll keep it or use vultr.
            f"cd {REMOTE_PATH} && sed -i 's/server_name www.neosoul.me localhost;/server_name www.neosoul.me vultr localhost;/g' doc/nginx_agentmate.conf",
            f"cd {REMOTE_PATH} && sed -i 's/server_name www.neosoul.me;/server_name www.neosoul.me vultr;/g' doc/nginx_agentmate.conf",
            f"cd {REMOTE_PATH} && yes 'y' | python3 initial_deploy.py",
            f"ufw allow 80/tcp && ufw allow 443/tcp && ufw reload || true"
        ]
        
        for cmd in commands:
            print(f"Executing: {cmd}")
            stdin, stdout, stderr = ssh.exec_command(cmd)
            # Paramiko reads might be slow, let's wait for the channel to close
            exit_status = stdout.channel.recv_exit_status()
            out = stdout.read().decode('utf-8').strip()
            err = stderr.read().decode('utf-8').strip()
            if out: print(out)
            if err: print(f"ERR: {err}")
            print(f"Exit Status: {exit_status}")
            
    except Exception as e:
        print(f"Error: {e}")
    finally:
        ssh.close()
        print("Connection closed.")

if __name__ == "__main__":
    deploy()
