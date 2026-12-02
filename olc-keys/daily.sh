#!/bin/bash
# Ежедневно: отключить просроченные ключи olcRTC и предупредить владельца о скором окончании.
OWNER_VK_ID="${OWNER_VK_ID:?укажи VK id владельца}"
VK_ENV="${VK_ENV:-/opt/ai-bot/.env}"   # файл с VK_GROUP_TOKEN
T=$(cat /opt/olc-keys/data/api_token); A=http://127.0.0.1:8740
VK=$(grep -E '^VK_GROUP_TOKEN=' $VK_ENV | cut -d= -f2- | tr -d "\"'")
vk(){ curl -s -m 20 https://api.vk.com/method/messages.send --data-urlencode "access_token=$VK" -d v=5.199 -d user_id=$OWNER_VK_ID -d random_id=$RANDOM$RANDOM --data-urlencode "message=$1" >/dev/null; }
gone=$(curl -s -m 10 -X POST -H "Authorization: Bearer $T" $A/expire | python3 -c "import json,sys;print(', '.join(json.load(sys.stdin)))")
[ -n "$gone" ] && vk "⛔ Ключи VPN истекли и отключены: $gone"
soon=$(curl -s -m 10 -H "Authorization: Bearer $T" "$A/expiring?days=3" | python3 -c "import json,sys;print('\n'.join(f\"{c['name']} — до {c['expires_h']}\" for c in json.load(sys.stdin)))")
[ -n "$soon" ] && vk "⏳ Скоро заканчиваются ключи VPN:
$soon
Продлить: 🔑 Ключи VPN → ⏳ Продлить"
exit 0
