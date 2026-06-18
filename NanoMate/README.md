# NanoMate

NanoMate is an extensible AI agent framework based on `nanobot_core`. It uses a "core-as-dependency + plugin-based extension" architecture to avoid Git conflicts and ensure seamless updates.

## 🚀 Getting Started

### Prerequisites
- **Node.js 18+**
- **Python 3.11+**
- **[uv](https://astral.sh/uv/)** (Required for dependency management)

### 1. Prepare Checkout
NanoMate ships bundled skills directly under `NanoMate/nanobot_core/nanobot/skills`.
If your checkout contains submodules for other components, initialize them first:
```bash
git submodule update --init --recursive
```

### 2. Setup Environment
Use `uv` to synchronize dependencies and create a virtual environment automatically:
```bash
uv sync --all-extras
```

### 3. Run Backend Service
The backend runs on port **18000** by default. 

**Recommended (All Platforms):**
```bash
uv run python backend/main.py
```

**macOS/Linux Shortcut:**
```bash
./start_backend_mac.sh
```

### 4. Run Frontend Web UI
1. Navigate to the web directory:
   ```bash
   cd web
   ```
2. Install dependencies:
   ```bash
   npm install
   ```
3. Start the development server:
   ```bash
   npm run dev
   ```
4. Access the Admin Panel at `http://localhost:5173` (or the port shown in your terminal).

---

## 🛠 Command Line Interface (CLI)

To use the `nanobot` CLI within the NanoMate environment, use the `run_nanomate.py` wrapper to ensure all extensions and patches are loaded:

```bash
# Example: Run the agent in interactive mode
uv run ./run_nanomate.py run
```

---

## 🧩 Extensions & Skills Integration

NanoMate loads custom workspace skills from `<workspace>/skills` and bundled skills from
`NanoMate/nanobot_core/nanobot/skills`. The curated OpenClaw skill set is vendored into the
bundled skills directory, so runtime submodule mounting is no longer required.

### Add or Update Skills
Add project-specific skills to your active workspace `skills/` directory. For bundled skill
updates, edit or replace the corresponding directory in `NanoMate/nanobot_core/nanobot/skills`.

### Troubleshooting Skills
If a skill is missing, check that its directory contains a `SKILL.md` file and that it appears
under either the workspace `skills/` directory or `NanoMate/nanobot_core/nanobot/skills`.
