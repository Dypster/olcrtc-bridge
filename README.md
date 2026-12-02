# olcRTC-мост: VPN в обход белых списков мобильного интернета

Рабочая схема (проверено 02.12.2026 на Yota/МегаФон в режиме белых списков):
телефон и зарубежный сервер «встречаются» внутри видеовстречи разрешённого
российского сервиса, трафик идёт под видом видеопотока.

```
Телефон (Ghostlane) ⇄ видеовстреча DION (в белом списке) ⇄ olcRTC-сервер на VPS ⇄ интернет
```

- Сервер (olcRTC в Docker) заходит во встречу **гостем** и ждёт.
- Клиент заходит в ту же встречу тоже гостем.
- Данные упакованы в VP8-«видео» (`vp8channel`) и зашифрованы ключом клиента
  (XChaCha20). Сервис видит только видеопоток.
- Входящие порты на VPS не нужны — только исходящие соединения.

Всё нужное лежит в этом репозитории:

- **Сервер** — исходники olcRTC со всеми зависимостями (`olcrtc/src`, сборка без интернета)
  и готовый бинарник `bin/olcrtc-linux-amd64`.
- **Клиент Ghostlane 1.0.514** (первая версия с DION) — установщики в разделе
  **Releases** этого репозитория: Android (`.apk`), Windows (`.exe` и portable `.zip`),
  macOS (`.dmg`), Linux (`.AppImage`). Контрольные суммы — `clients-SHA256SUMS.txt`.

## Что внутри

| Папка | Что это |
|---|---|
| `olcrtc/src/` | исходники olcRTC 0.16.0 + `vendor/` (все Go-зависимости) |
| `olcrtc/Dockerfile` | сборка образа из `olcrtc/src` (Go → alpine, ~43 МБ), работает без сети |
| `bin/olcrtc-linux-amd64` | готовый статический бинарник сервера/клиента |
| Releases | установщики приложения Ghostlane для телефонов и ПК |
| `licenses/` | тексты лицензий olcRTC (Apache-2.0) и Ghostlane (MIT) |
| `olcrtc/tunnel/` | конфиг и compose туннеля (сервер в комнате DION) |
| `olc-keys/` | сервис ключей: по ключу на клиента, сроки, отзыв на лету (Python stdlib, API на 127.0.0.1:8740) |
| `systemd/` | `.path`-юнит: при изменении `keys.txt` шлёт SIGHUP туннелю → кольцо ключей перечитывается без перезапуска |
| `watchdog/` | сторож: раз в 10 мин поднимает тест-клиент, открывает сайт через туннель, при 2 провалах подряд пишет в VK |
| `vk-bot/olc_keys_vk.py` | модуль для VK-бота: кнопка «🔑 Ключи VPN» только для владельца — создать / список / продлить / отключить, выдаёт ссылку-ключ и ссылки на приложение |

## Развёртывание (Linux + Docker)

1. **Встреча.** Зарегистрироваться на dion.vc (бесплатно), создать встречу,
   включить гостевой доступ по ссылке, без зала ожидания. Ссылка вида
   `https://dion.vc/event/xxx-xxx-xxx`.
2. **Образ olcRTC** (из исходников в репозитории):
   ```sh
   cd olcrtc && docker build -t olcrtc:0.16.0 .
   ```
   Без Docker можно взять готовый `bin/olcrtc-linux-amd64 server.yaml`.
3. **Сервис ключей:**
   ```sh
   mkdir -p /opt/olcrtc/keys olc-keys/data
   openssl rand -hex 24 > olc-keys/data/api_token
   cp olc-keys/data/tunnels.example.json olc-keys/data/tunnels.json   # вписать ссылку на встречу
   # первый (системный) ключ — без него сервис откажется писать пустое кольцо:
   python3 - <<'PY'
   import json,secrets,time
   json.dump({"clients":[{"name":"_owner","key":secrets.token_hex(32),"created":int(time.time()),
              "expires":None,"status":"active","system":True}]}, open("olc-keys/data/clients.json","w"))
   PY
   cd olc-keys && docker-compose up -d
   ```
4. **Туннель:** в `olcrtc/tunnel/server.yaml` вписать ссылку на встречу,
   `docker-compose up -d`. В логах должно быть `Link connected`.
5. **Перечитывание ключей:** скопировать `systemd/*` в `/etc/systemd/system/`,
   `systemctl enable --now olcrtc-keys-reload.path`.
6. **Сторож и сроки (cron):**
   ```
   */10 * * * * OWNER_VK_ID=<id> flock -n /run/olcrtc-wd.lock /opt/olcrtc/watchdog.sh
   0 10 * * *   OWNER_VK_ID=<id> /opt/olc-keys/daily.sh
   ```
   Сторожу нужен `wd-client.yaml` в папке туннеля (как `client.example.yaml`,
   режим `cnc`, свой порт SOCKS) с отдельным ключом из кольца.
7. **VK-бот:** положить `olc_keys_vk.py` в пакет бота, задать `VK_OWNER_ID`,
   в обработчике входящих вызвать `set_current_user(id)` и
   `handle(id, text, send, kb, main_menu_kb)` до остальной логики, а в главное
   меню добавить `menu_button_row()`.

API сервиса ключей (Bearer-токен): `GET /clients`, `POST /clients {name,days}`,
`POST /clients/<name>/extend {days}`, `DELETE /clients/<name>`,
`GET /clients/<name>/uris`, `POST /expire`, `GET /expiring?days=3`.

Формат ключа клиента:
`olcrtc://dion?vp8channel@<ссылка на встречу>#<64 hex>$<подпись>`

## Грабли, на которые мы наступили

- **Сеть Docker:** для DION и МТС Линк контейнеру нужна `network_mode: host` —
  в обычной bridge-сети ICE не соединяется. С `net.ice_local_ip` тоже не работало.
- **VK Звонки** (WDTT, CSQTT, vk-turn-proxy) — 02.12.2026 VK запретил анонимный
  вход: `960 Call requires auth: anonymous calls are disabled`.
- **SaluteJazz** — в тот же день: `403 anonymous rooms are disabled`.
- **Jitsi** — работает, но серверы Jitsi не в белых списках (на Yota — refused).
- **МТС Линк** — работал на Yota, но через ~2 часа начал отвечать `403` на
  `guestlogin` нашему серверу. Вероятно, из-за частых гостевых входов сторожа
  с зарубежного IP. Вывод: **не проверять туннель новым гостем слишком часто.**
- **DION** обрывает звонок примерно раз в 90 минут — olcRTC переподключается сам.
- Все клиенты в одной встрече делят одну полосу (~7 Мбит/с) — при росте
  числа клиентов поднимать несколько встреч/туннелей.
- Любой из сервисов может закрыть гостевой вход в любой день — держать запасной канал.

## Клиентам

Установщик из Releases → в приложении «+» → вставить ключ `olcrtc://…` → подключиться.
Скачивать по Wi-Fi: при белых списках GitHub не открывается.

## Сторонний код

olcRTC © авторы olcrtc / ghostlane-project, лицензия Apache-2.0 (`licenses/olcrtc-*`).
Ghostlane © alananisimov, лицензия MIT (`licenses/ghostlane-MIT.txt`).
Файлы включены без изменений, кроме добавленного `olcrtc/src/vendor/`.

## Ресурсы

Туннель ~20–35 МБ RAM и ~0,1 ядра в простое; сервис ключей ~20 МБ.
