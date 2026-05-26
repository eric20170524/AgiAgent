
如果你可以通过云服务商的网页终端（VNC/Web Console）登录到该生产服务器，请依次执行以下命令来定位问题根源：

  1. 检查 SSH 服务状态与核心日志
  查看 sshd 是否在正常运行，以及它为什么主动切断连接：

   1 # 查看 SSH 服务当前运行状态和近期报错
   2 sudo systemctl status ssh
   3
   4 # 查看系统安全与认证日志（重点查看被拒绝的 IP 或 fatal error）
   5 sudo tail -n 50 /var/log/auth.log
   6
   7 # 或者通过 journalctl 查看详细日志
   8 sudo journalctl -u ssh -n 50 --no-pager
  💡 常见情况：如果日志里写着 refused connect from [你的IP]，通常是被防火墙或 TCP Wrappers 拦截。

  2. 排查防暴力破解工具 (Fail2Ban)
  这是最常见的原因。如果你之前尝试部署时密码错了或者连接过频，Fail2Ban 会把你的 IP 封禁：

   1 # 查看 fail2ban 的 sshd 监狱状态（如果安装了的话）
   2 sudo fail2ban-client status sshd
   3
   4 # 如果发现你的 IP 被 ban 了，解封命令：
   5 # sudo fail2ban-client set sshd unbanip <你的外网IP>

  3. 排查防火墙 (iptables / ufw) 拦截策略
  查看系统层面是否有针对 22 端口或你所在 IP 的 DROP/REJECT 规则：

   1 # 检查 ufw 状态
   2 sudo ufw status
   3
   4 # 检查 iptables 规则链（重点看有没有直接 drop 22 端口的规则）
   5 sudo iptables -L -n | grep 22

  4. 排查 TCP Wrappers 限制
  有时候老旧的系统配置或自动化脚本会把 IP 加到黑名单：

   1 # 检查是否有明确拒绝的规则
   2 cat /etc/hosts.deny | grep -v "^#"

  5. 排查 SSH 并发限制 (MaxStartups) 或内存溢出
  如果服务器受到针对 SSH 端口的扫描攻击，耗尽了未认证连接池（MaxStartups），或者服务器内存耗尽杀死了 SSH 进程：

   1 # 查看系统内存是否耗尽发生 OOM (Out of Memory)
   2 dmesg -T | grep -i "Out of memory"
   3
   4 # 查看当前有多少个挂起的 SSH 连接
   5 netstat -tnpa | grep 'ESTABLISHED.*sshd'
   6
   7 # 检查 sshd_config 中是否 MaxStartups 设置过小
   8 grep MaxStartups /etc/ssh/sshd_config

  修复建议
  如果通过上述命令发现 sshd 服务直接挂了，或者处于假死状态，在云端控制台最快的恢复方法是重启 SSH 服务：
   1 sudo systemctl restart ssh
  如果是 IP 被拦截，请将你目前的公网 IP 加白，或者使用 fail2ban-client unbanip 放行。查明原因后，请告诉我，我们可以继续部署。
  
---
方案 B：修改默认端口（治本防扫描）
  把 SSH 端口从 22 改成其他不常用的端口（例如 22222），可以立刻避开 99% 的机器扫描。

   1 sed -i 's/.*Port 22.*/Port 22222/g' /etc/ssh/sshd_config
   2 systemctl restart ssh
  注意：如果你改了端口，请记得把你在云服务商那边的防火墙（安全组）以及 ufw 的 22222 端口放行：ufw allow 22222/tcp。并且告诉我新端口是多少，我需要修改部署脚本。
   
---

## Vultr SSH 安全加固

#### 1. 先安装 fail2ban（快速减少攻击日志和封禁恶意 IP）
```bash
sudo apt update
sudo apt install fail2ban -y
```

安装后 fail2ban 默认就会保护 SSH（检测失败登录并临时封禁 IP）。  
检查状态：
```bash
sudo systemctl status fail2ban
sudo fail2ban-client status sshd   # 查看是否已经 ban 了一些 IP
```

#### 2. 强烈推荐：改用 **SSH 密钥登录 + 禁用密码登录**（最有效防暴力破解）
这是 Vultr 官方和社区推荐的最佳实践。

**步骤 A：在你的本地电脑生成 SSH 密钥**（如果还没生成）：（doc/SSHKey/ 目录下）
```bash
ssh-keygen -t ed25519 -C "你的备注"
```
一路回车即可（或设置 passphrase 更安全）。

**步骤 B：把公钥上传到服务器**（在 Web Console 中操作）：
```bash
mkdir -p ~/.ssh
chmod 700 ~/.ssh
nano ~/.ssh/authorized_keys   # 把你本地生成的 id_ed25519.pub 内容粘贴进去
chmod 600 ~/.ssh/authorized_keys
```

**步骤 C：修改 SSH 配置禁用密码和 root 直接登录**（推荐）：
```bash
sudo nano /etc/ssh/sshd_config
```

找到并修改（或添加）以下内容：
```
PermitRootLogin prohibit-password     # 允许用密钥登录 root，但禁用密码（最安全）
# 或者彻底禁用 root 登录（推荐新建普通用户）：
# PermitRootLogin no

PasswordAuthentication no
PubkeyAuthentication yes
```

保存后重启 SSH：
```bash
sudo systemctl restart ssh
```

**测试**：在本地用密钥登录：
```bash
ssh root@你的VPS-IP
```
成功后，密码登录就失效了，暴力破解基本无效。
