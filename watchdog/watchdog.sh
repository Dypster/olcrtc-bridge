#!/bin/bash
# Сторож olcRTC: проверяет туннели тестовым клиентом, шлёт в VK только смену состояния.
set -u
OWNER_VK_ID="${OWNER_VK_ID:?укажи VK id владельца}"
VK_ENV="${VK_ENV:-/opt/ai-bot/.env}"   # файл с VK_GROUP_TOKEN
STATE=/opt/olcrtc/watchdog.state; LOG=/opt/olcrtc/watchdog.log
TUNNELS="dion:18810 jitsi:18808"
touch "$STATE"
vk() {
  local T; T=$(grep -E '^VK_GROUP_TOKEN=' $VK_ENV | cut -d= -f2- | tr -d "\"'")
  curl -s -m 20 https://api.vk.com/method/messages.send --data-urlencode "access_token=$T" -d v=5.199 \
    -d user_id=$OWNER_VK_ID -d random_id=$RANDOM$RANDOM --data-urlencode "message=$1" >/dev/null
}
check() { # $1 name $2 port -> 0 ok
  local name=$1 port=$2 c="olc-wd-$1"
  [ "$(docker inspect -f '{{.State.Running}}' olcrtc-$name 2>/dev/null)" = "true" ] || { echo "контейнер olcrtc-$name не запущен"; return 1; }
  docker rm -f "$c" >/dev/null 2>&1
  docker run -d --name "$c" --network host --memory 128m -v /opt/olcrtc/$name:/cfg:ro olcrtc:0.16.0 /cfg/wd-client.yaml >/dev/null || { echo "не стартовал клиент"; return 1; }
  local ok=1
  for i in $(seq 1 20); do docker logs "$c" 2>&1 | grep -q 'SOCKS5 server listening' && { ok=0; break; }; sleep 3; done
  if [ $ok -eq 0 ]; then
    ok=1
    for u in https://ya.ru https://www.google.com; do
      code=$(curl -s -o /dev/null -m 25 -w '%{http_code}' --socks5-hostname 127.0.0.1:$port $u)
      case $code in 2*|3*) ok=0; break;; esac
    done
    [ $ok -ne 0 ] && echo "туннель поднялся, но сайты не открываются"
  else
    echo "клиент не подключился: $(docker logs "$c" 2>&1 | grep -iE 'fail|error' | tail -1 | sed -E 's#/j/[0-9]+/[0-9]+#/j/***#g' | cut -c1-160)"
  fi
  docker rm -f "$c" >/dev/null 2>&1
  return $ok
}
for t in $TUNNELS; do
  name=${t%%:*}; port=${t##*:}
  if reason=$(check $name $port); then st=ok; else
    sleep 20; if reason2=$(check $name $port); then st=ok; else st=fail; reason=${reason2:-$reason}; fi
  fi
  prev=$(grep "^$name=" "$STATE" | cut -d= -f2); prev=${prev:-ok}
  rc=$(docker logs olcrtc-$name 2>&1 | grep -c "Link connected")
  echo "$(date '+%F %T') $name $st переподключений=$rc ${reason:-}" >> "$LOG"
  if [ "$st" != "$prev" ]; then
    if [ "$st" = fail ]; then vk "⚠️ VPN olcRTC: туннель «$name» не работает (2 проверки подряд). ${reason:-}"
    else vk "✅ VPN olcRTC: туннель «$name» снова работает."; fi
  fi
  sed -i "/^$name=/d" "$STATE"; echo "$name=$st" >> "$STATE"
done
tail -n 2000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
