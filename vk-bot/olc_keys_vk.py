"""Выдача ключей olcRTC через VK-бота. Только для владельца (VK_OWNER_ID).

Ключи хранит контейнер olc-keys (127.0.0.1:8740), здесь только меню и диалог.
"""
from __future__ import annotations

import logging
import os
import threading
from urllib.parse import quote

import requests

log = logging.getLogger(__name__)

OWNER_ID = int(os.environ.get("VK_OWNER_ID", "0"))
API = "http://127.0.0.1:8740"
TOKEN_FILE = "/opt/olc-keys/data/api_token"

BTN_MENU = "🔑 Ключи VPN"
BTN_NEW = "➕ Новый ключ"
BTN_LIST = "📋 Список ключей"
BTN_EXTEND = "⏳ Продлить"
BTN_REVOKE = "⛔ Отключить"
BTN_LINKS = "🔗 Ссылки клиента"
BTN_BACK = "Назад"
BTN_CANCEL = "Отмена"

APPS_TEXT = (
    "📲 Приложение Ghostlane (скачивать по Wi-Fi — GitHub при белых списках не открывается):\n"
    "Android: https://github.com/Dypster/olcrtc-bridge/releases/download/clients-1.0.514/Ghostlane-1.0.514-android.apk\n"
    "Windows: https://github.com/Dypster/olcrtc-bridge/releases/download/clients-1.0.514/Ghostlane-1.0.514-windows-amd64.exe\n"
    "Mac, Linux и другие: https://github.com/Dypster/olcrtc-bridge/releases\n\n"
    "Как подключиться: установить → «+» → вставить ссылку-ключ выше → подключиться."
)

_state: dict[int, dict] = {}
_current = threading.local()


def set_current_user(vk_user_id: int | None):
    _current.id = vk_user_id


def is_owner(vk_user_id: int | None) -> bool:
    return vk_user_id == OWNER_ID


def menu_button_row() -> list[str] | None:
    """Ряд с кнопкой для главного меню — только владельцу."""
    return [BTN_MENU] if is_owner(getattr(_current, "id", None)) else None


def _token() -> str:
    with open(TOKEN_FILE) as f:
        return f.read().strip()


def _api(method: str, path: str, json_body: dict | None = None):
    r = requests.request(method, API + path, json=json_body, timeout=15,
                         headers={"Authorization": "Bearer " + _token()})
    try:
        data = r.json()
    except ValueError:
        data = {"error": r.text[:200]}
    if r.status_code >= 400:
        raise RuntimeError(data.get("error") if isinstance(data, dict) else str(data))
    return data


def _menu_kb(kb):
    return kb([[BTN_NEW, BTN_LIST], [BTN_LINKS, BTN_EXTEND], [BTN_REVOKE], [BTN_BACK]])


def _names_kb(kb, names: list[str]):
    rows = [names[i:i + 2] for i in range(0, min(len(names), 16), 2)]
    return kb(rows + [[BTN_CANCEL]])


def _days_kb(kb):
    return kb([["7", "30", "90"], ["180", "365"], [BTN_CANCEL]])


def _client_names() -> list[str]:
    return [c["name"] for c in _api("GET", "/clients") if c["status"] == "active"]


def _send_links(send, uid: int, name: str, expires_h: str, uris: list[dict]):
    send(uid, f"✅ Ключ «{name}» до {expires_h}. Ниже ссылки — перешли клиенту "
              f"(приложение Ghostlane, ссылку вставить через «+»):")
    for u in uris:
        send(uid, u["uri"])
    send(uid, APPS_TEXT)


def handle(vk_user_id: int, text: str, send, kb, main_menu_kb) -> bool:
    """True — сообщение обработано здесь. Для не-владельца всегда False."""
    if not is_owner(vk_user_id):
        return False
    uid = vk_user_id
    st = _state.get(uid)

    if text == BTN_MENU:
        _state.pop(uid, None)
        send(uid, "Ключи VPN (olcRTC):", _menu_kb(kb))
        return True

    if st is None and text not in (BTN_NEW, BTN_LIST, BTN_EXTEND, BTN_REVOKE, BTN_LINKS):
        return False

    try:
        if text in (BTN_CANCEL, BTN_BACK) and st is not None:
            _state.pop(uid, None)
            send(uid, "Отменено.", _menu_kb(kb))
            return True

        if text == BTN_NEW:
            _state[uid] = {"step": "new_name"}
            send(uid, "Имя клиента (латиница/кириллица, цифры, пробел, дефис), например: Иван", kb([[BTN_CANCEL]]))
            return True
        if text == BTN_LIST:
            _state.pop(uid, None)
            items = _api("GET", "/clients")
            if not items:
                send(uid, "Клиентов пока нет.", _menu_kb(kb))
            else:
                lines = [f"{'🟢' if c['status'] == 'active' else '🔴'} {c['name']} — до {c['expires_h']}" for c in items]
                send(uid, f"Клиенты ({len(items)}):\n" + "\n".join(lines), _menu_kb(kb))
            return True
        if text in (BTN_EXTEND, BTN_REVOKE, BTN_LINKS):
            names = _client_names()
            if not names:
                send(uid, "Активных клиентов нет.", _menu_kb(kb))
                return True
            step = {BTN_EXTEND: "extend_name", BTN_REVOKE: "revoke_name", BTN_LINKS: "links_name"}[text]
            _state[uid] = {"step": step}
            send(uid, "Выбери клиента (или напиши имя):", _names_kb(kb, names))
            return True

        step = st["step"]
        if step == "new_name":
            st.update(step="new_days", name=text.strip())
            send(uid, f"На сколько дней ключ для «{text.strip()}»?", _days_kb(kb))
            return True
        if step == "new_days":
            if not text.strip().isdigit():
                send(uid, "Нужно число дней.", _days_kb(kb))
                return True
            _state.pop(uid, None)
            d = _api("POST", "/clients", {"name": st["name"], "days": int(text.strip())})
            _send_links(send, uid, d["name"], d["expires_h"], d["uris"])
            send(uid, "Готово.", _menu_kb(kb))
            return True
        if step == "links_name":
            _state.pop(uid, None)
            d = _api("GET", f"/clients/{quote(text.strip())}/uris")
            for u in d["uris"]:
                send(uid, u["uri"])
            send(uid, APPS_TEXT)
            send(uid, f"Ссылки «{d['name']}» выше.", _menu_kb(kb))
            return True
        if step == "extend_name":
            st.update(step="extend_days", name=text.strip())
            send(uid, f"На сколько дней продлить «{text.strip()}»?", _days_kb(kb))
            return True
        if step == "extend_days":
            if not text.strip().isdigit():
                send(uid, "Нужно число дней.", _days_kb(kb))
                return True
            _state.pop(uid, None)
            d = _api("POST", f"/clients/{quote(st['name'])}/extend", {"days": int(text.strip())})
            send(uid, f"⏳ «{d['name']}» продлён до {d['expires_h']}. Ссылки прежние.", _menu_kb(kb))
            return True
        if step == "revoke_name":
            st.update(step="revoke_confirm", name=text.strip())
            send(uid, f"Отключить «{text.strip()}»? Клиент сразу потеряет доступ.",
                 kb([["Да, отключить"], [BTN_CANCEL]]))
            return True
        if step == "revoke_confirm":
            _state.pop(uid, None)
            if text != "Да, отключить":
                send(uid, "Отменено.", _menu_kb(kb))
                return True
            d = _api("DELETE", f"/clients/{quote(st['name'])}")
            send(uid, f"⛔ «{d['revoked']}» отключён.", _menu_kb(kb))
            return True
    except Exception as e:  # noqa: BLE001
        log.exception("olc_keys_vk")
        _state.pop(uid, None)
        send(uid, f"Ошибка: {e}", _menu_kb(kb))
        return True

    _state.pop(uid, None)
    return False
