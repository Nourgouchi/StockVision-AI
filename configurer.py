from pathlib import Path
import secrets


def configure():
    path = Path(".env")
    if path.exists():
        print("Configuration .env existante conservee.")
        return
    pwd = secrets.token_hex(20)
    values = dict(POSTGRES_PASSWORD=pwd,
                  DOCKER_DATABASE_URL=f"postgresql+psycopg://stockvision:{pwd}@postgres:5432/stockvision",
                  APP_SECRET=secrets.token_hex(48), SUPERSET_SECRET_KEY=secrets.token_hex(48))
    for key in ("ADMIN_PASSWORD", "ANALYSTE_PASSWORD", "GESTIONNAIRE_PASSWORD",
                "SUPERSET_ADMIN_PASSWORD", "GRAFANA_ADMIN_PASSWORD"):
        values[key] = secrets.token_urlsafe(16)
    with path.open("x",encoding="utf-8") as out:
        for line in Path(".env.example").read_text(encoding="utf-8-sig").splitlines():
            key=line.partition("=")[0]
            print(f"{key}={values[key]}" if key in values else line,file=out)
    print("Identifiants locaux dans .env. Ne jamais diffuser ce fichier.")

if __name__ == "__main__":
    configure()
