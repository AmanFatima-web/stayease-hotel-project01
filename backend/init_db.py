"""Create tables and the first admin user. Run once on VM2."""
import getpass
import bcrypt
from app import app, db, User

with app.app_context():
    db.create_all()
    username = input("Admin username: ").strip()
    pw = getpass.getpass("Admin password (min 8 chars): ")
    if len(pw) < 8:
        raise SystemExit("Password too short")
    user = User.query.filter_by(username=username).first()
    hashed = bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=12)).decode()
    if user:
        user.role, user.password_hash = "admin", hashed
    else:
        db.session.add(User(username=username, password_hash=hashed, role="admin"))
    db.session.commit()
    print("Tables ready, admin user saved.")
