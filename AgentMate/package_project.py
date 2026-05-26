import os
import zipfile
import datetime
import sys

def package_project():
    # 始终以脚本所在目录作为项目根目录
    project_root = os.path.dirname(os.path.abspath(__file__))
    os.chdir(project_root)
    
    # 配置
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    project_name = "AgentMate"
    output_filename = f"{project_name}_Release_{timestamp}.zip"
    
    # 需要排除的目录（这些将由 deploy.py 在部署时自动生成或属于开发工具私有）
    EXCLUDE_DIRS = {
        '.git', '.idea', '.vscode', '.claude', # 版本控制与 IDE
        'node_modules',                        # 前端依赖（deploy.py 会 npm install）
        '.venv', 'venv', 'env',                # Python 虚拟环境（deploy.py 会创建）
        '__pycache__',                         # Python 字节码
        'dist', 'build', 'out',                # 旧的构建产物
        'logs', 'tmp', 'temp',                 # 运行日志与临时文件
        '.pytest_cache', '.mypy_cache',        # 测试缓存
        'cache', 'storage',                    # 运行时缓存数据
        '.vite'                                # Vite 缓存
    }
    
    # 需要排除的特定文件
    EXCLUDE_FILES = {
        '.DS_Store',                           # macOS 隐藏文件
        'thumbs.db',                           # Windows 隐藏文件
        output_filename,                       # 不打包压缩包本身
        '.env',                                # 敏感配置文件（由 deploy.py 或手动创建）
        'package-lock.json', 'yarn.lock',      # 锁定文件（可选，但通常在目标环境重新生成更稳妥）
        '.gitignore', '.gitmodules'
    }
    
    # 需要排除的扩展名
    EXCLUDE_EXTENSIONS = {
        '.pyc', '.pyo', '.pyd', '.zip', '.tar', '.gz', '.log', '.sql',
        '.db', '.sqlite', '.sqlite3'           # 本地开发数据库
    }

    print(f"🚀 开始打包项目: {project_name}")
    print(f"📍 项目根目录: {project_root}")
    print(f"📦 输出文件名: {output_filename}")
    print("-" * 50)

    try:
        count = 0
        with zipfile.ZipFile(output_filename, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for root, dirs, files in os.walk("."):
                # 修改 dirs 列表以原地排除目录（防止 walk 进入这些目录）
                dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
                
                for file in files:
                    file_path = os.path.join(root, file)
                    
                    # 过滤特定文件
                    if file in EXCLUDE_FILES:
                        continue
                        
                    # 过滤后缀
                    _, ext = os.path.splitext(file)
                    if ext.lower() in EXCLUDE_EXTENSIONS:
                        continue
                    
                    # 计算在 zip 中的相对路径
                    rel_path = os.path.relpath(file_path, ".")
                    
                    # 排除脚本自身（可选）
                    if rel_path == os.path.basename(__file__):
                        continue

                    zipf.write(file_path, rel_path)
                    count += 1
                    if count % 20 == 0:
                        print(f"  + 已打包 {count} 个文件...")

        print("-" * 50)
        print(f"✅ 打包成功!")
        print(f"总计文件: {count}")
        print(f"文件大小: {os.path.getsize(output_filename) / (1024*1024):.2f} MB")
        print(f"提示: 请将此压缩包上传至 Ubuntu 服务器，解压后运行 'python3 initial_deploy.py' 即可。")

    except Exception as e:
        print(f"❌ 打包过程中出错: {e}")

if __name__ == "__main__":
    package_project()
