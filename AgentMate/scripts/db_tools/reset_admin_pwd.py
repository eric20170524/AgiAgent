from app.database import SessionLocal
from app.models import User
from app.utils.security import get_password_hash

def main():
    db = SessionLocal()
    user = db.query(User).filter(User.email == "root@agentmate.ai").first()
    if user:
        user.password_hash = get_password_hash("root_password")
        db.commit()
        print("Password reset successfully for root@agentmate.ai")
    else:
        print("User root@agentmate.ai not found!")
    db.close()

if __name__ == "__main__":
    main()
