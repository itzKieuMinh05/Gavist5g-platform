#!/bin/sh
set -eu

attempt=0
case "$DORIS_USER" in
    ""|*[!a-zA-Z0-9_]*)
        echo "DORIS_USER may contain only letters, digits, and underscores." >&2
        exit 1
        ;;
esac
case "$DORIS_DB" in
    ""|[!a-z]*|*[!a-z0-9_]*)
        echo "DORIS_DB must start with a lowercase letter and contain only lowercase letters, digits, and underscores." >&2
        exit 1
        ;;
esac
escaped_password=$(printf '%s' "$DORIS_PASSWORD" | sed -e 's/\\/\\\\/g' -e "s/'/''/g")
until mysql --connect-timeout=3 --host=doris-fe --port=9030 --user=root --execute="SELECT 1" >/dev/null 2>&1; do
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 60 ]; then
        echo "Doris FE did not become ready on port 9030." >&2
        exit 1
    fi
    sleep 5
done

sed "s/gavist5g_warehouse/$DORIS_DB/g" /scripts/traffic_warehouse.sql |
    mysql --host=doris-fe --port=9030 --user=root
mysql --host=doris-fe --port=9030 --user=root --execute="
CREATE USER IF NOT EXISTS '${DORIS_USER}'@'%' IDENTIFIED BY '${escaped_password}';
GRANT SELECT_PRIV, LOAD_PRIV ON ${DORIS_DB}.* TO '${DORIS_USER}'@'%';
"
echo "Doris database ${DORIS_DB}, OLAP tables, and application user are ready."
