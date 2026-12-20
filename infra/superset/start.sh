set -eu

: "${SUPERSET_ADMIN_PASSWORD:?Set SUPERSET_ADMIN_PASSWORD}"
: "${SUPERSET_SECRET_KEY:?Set SUPERSET_SECRET_KEY}"
superset db upgrade
if [ ! -f /app/superset_home/.stockvision-initialized ]; then
    superset fab create-admin --username admin --firstname StockVision --lastname Admin \
        --email admin@example.invalid --password "$SUPERSET_ADMIN_PASSWORD"
    superset init
    touch /app/superset_home/.stockvision-initialized
fi
exec gunicorn --bind 0.0.0.0:8088 --workers 1 --timeout 120 'superset.app:create_app()'
