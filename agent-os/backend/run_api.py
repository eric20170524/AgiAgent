import uvicorn
import os

if __name__ == "__main__":
    # Host on 0.0.0.0 and port 18080, reload enabled if in development
    uvicorn.run("backend.main:app", host="0.0.0.0", port=18080, reload=True)
