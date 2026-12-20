"""Seed the isolated demonstration only, without modifying existing accounts."""
import os
from sqlalchemy import text
from stockvision import db
from stockvision.seed_auto import seed
from stockvision.security import password_hash

def main():
    seed()
    with db.engine.begin() as conn:
        for role in ("analyste", "gestionnaire"):
            password = os.environ[role.upper()+"_PASSWORD"]
            if len(password) < 12:
                raise ValueError("Mot de passe trop court")
            conn.execute(text("INSERT INTO users(username,password_hash,role) VALUES (:role,:digest,:role) ON CONFLICT DO NOTHING"),
                         {"role":role,"digest":password_hash(password)})

if __name__ == "__main__":
    main()
