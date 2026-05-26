<div align="center">
<img width="1200" height="475" alt="GHBanner" src="https://github.com/user-attachments/assets/0aa67016-6eaf-458a-adb2-6e31a0763ed6" />
</div>

# Run and deploy your AI Studio app

This contains everything you need to run your app locally.

View your app in AI Studio: https://ai.studio/apps/b56dd2bf-c34f-4697-93bf-4341cec79b1c

## Run Locally

**Prerequisites:** Node.js 18+, Python 3.11+, [uv](https://astral.sh/uv/) (recommended)

This project features a decoupled frontend and backend. The Gemini API Key and other models are configured dynamically via the AgentMate Settings UI.

### 1. Backend Setup & Run

The backend runs on port **18001** by default.

- **macOS/Linux:**
  ```bash
  ./start_backend.sh
  ```
- **Windows:**
  ```cmd
  start_backend.bat
  ```

*Note: These scripts automatically check for a `.venv` directory, kill existing processes on port 18001, and start the Uvicorn server with hot-reload enabled.*

### 2. Frontend Setup & Run

1. Install dependencies:
   ```bash
   npm install
   ```
2. Run the development server:
   ```bash
   npm run dev
   ```
3. Access the UI at `http://localhost:5173` (or the port shown in your terminal).

---

## 🛠 Database Management (Alembic)
If you modify `backend/app/models.py`, you need to update the database schema safely:

1. Generate a migration script:
   ```bash
   cd backend
   alembic revision --autogenerate -m "Description of changes"
   ```
2. Apply the migration:
   ```bash
   alembic upgrade head
   ```