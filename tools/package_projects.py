import os
import zipfile
from pathlib import Path

# Setup paths
ROOT_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT_DIR / "dist"
TARGETS = ["bencao-graph", "NanoMate"]

# Directories and files to exclude from the zip
EXCLUDE_DIRS = {
    ".git", ".venv", ".idea", "__pycache__", ".pytest_cache", 
    ".ruff_cache", "bencao_graph.egg-info", "release_build", 
    ".pkg_cache", "node_modules", "dist", "build", ".claude"
}
EXCLUDE_EXTS = {".pyc", ".pyo", ".pyd", ".log", ".lock"}

def create_zip(target_name):
    target_path = ROOT_DIR / target_name
    if not target_path.exists():
        print(f"Error: Target directory {target_path} does not exist.")
        return

    DIST_DIR.mkdir(exist_ok=True)
    zip_filename = DIST_DIR / f"{target_name}.zip"

    print(f"Packaging {target_name} into {zip_filename.relative_to(ROOT_DIR)}...")

    with zipfile.ZipFile(zip_filename, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk(target_path):
            # Modify dirs in-place to prune the search tree
            dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]

            for file in files:
                file_path = Path(root) / file
                
                # Exclude specific file extensions
                if file_path.suffix in EXCLUDE_EXTS:
                    continue

                # We include the root folder name in the zip
                arcname = file_path.relative_to(target_path.parent)
                zipf.write(file_path, arcname)

    print(f"Successfully created {zip_filename.relative_to(ROOT_DIR)}")
    print(f"File size: {zip_filename.stat().st_size / (1024 * 1024):.2f} MB\n")

if __name__ == "__main__":
    print(f"Starting packaging process...\nRoot directory: {ROOT_DIR}\n")
    for target in TARGETS:
        create_zip(target)
    print("Packaging complete!")
