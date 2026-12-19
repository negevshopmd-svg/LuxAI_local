"""Smart home commands are explicit, local and matched against exact device names."""
from __future__ import annotations

import re

from luxai.home_assistant import HomeError, supported
from luxai.runtime_common import _tr3


_TEXT = {
    "idle": ("Проверьте подключение, чтобы получить список.", "Check the connection to load devices.", "Verifică legătura pentru a vedea dispozitivele."),
    "busy": ("Связываюсь с Home Assistant…", "Contacting Home Assistant…", "Contactez Home Assistant…"),
    "ok": ("Найдено устройств и сцен: {}", "Devices and scenes found: {}", "Dispozitive și scene găsite: {}"),
    "empty": ("Нет света, розеток или сцен.", "No lights, switches or scenes found.", "Nu am găsit lumini, întrerupătoare sau scene."),
    "token": ("Вставьте токен Home Assistant.", "Enter a Home Assistant token.", "Introdu un token Home Assistant."),
    "bad_token": ("Скопируйте токен целиком.", "Paste the complete token.", "Copiază tokenul în întregime."),
    "storage": ("Не удалось обновить токен в Windows.", "Windows could not update the token.", "Windows nu a putut actualiza tokenul."),
    "changed": ("Адрес изменён. Введите токен для нового адреса.", "Address changed. Enter a token for the new server.", "Adresa s-a schimbat. Introdu tokenul noului server."),
    "address": ("Нужен локальный адрес, например http://homeassistant.local:8123", "Use a local address such as http://homeassistant.local:8123", "Folosește o adresă locală, de exemplu http://homeassistant.local:8123"),
    "auth": ("Токен отклонён. Проверьте токен и права доступа.", "Token refused. Check token and permissions.", "Token refuzat. Verifică tokenul și permisiunile."),
    "certificate": ("Не удалось проверить сертификат HTTPS.", "Could not verify the HTTPS certificate.", "Nu am putut verifica certificatul HTTPS."),
    "offline": ("Нет ответа. Проверьте адрес и сеть.", "No response. Check the address and network.", "Niciun răspuns. Verifică adresa și rețeaua."),
    "invalid": ("Неожиданный ответ Home Assistant.", "Unexpected Home Assistant response.", "Răspuns neașteptat de la Home Assistant."),
    "rejected": ("Запрос отклонён. Проверьте адрес и права.", "Request refused. Check address and permissions.", "Cerere refuzată. Verifică adresa și permisiunile."),
    "unconfirmed": ("Результат не подтверждён. Обновите список перед повтором.", "Result unconfirmed. Refresh before retrying.", "Rezultat neconfirmat. Actualizează lista înainte să încerci din nou."),
    "disabled": ("Включите «Умный дом» в расширениях.", "Enable Smart home in Extensions.", "Activează Casa inteligentă în Extensii."),
    "local": ("Управление доступно только на этом ПК.", "Control is available only on this PC.", "Controlează dispozitivele doar de pe acest PC."),
    "voice_off": ("Команды отключены в настройках умного дома.", "Commands are disabled in Smart home settings.", "Comenzile sunt oprite în setările Casei inteligente."),
    "missing": ("Имя не найдено. Проверьте список устройств.", "Name not found. Check the device list.", "Nu găsesc numele. Verifică lista dispozitivelor."),
    "ambiguous": ("Несколько совпадений. Укажите точный ID или псевдоним.", "Several matches. Use a unique ID or alias.", "Mai multe potriviri. Spune un ID sau un alias unic."),
    "bad_alias": ("Одно имя на строку, например «стол = light.desk».", "Use one unique name per line, e.g. desk = light.desk.", "Scrie un nume unic pe rând, de exemplu birou = light.desk."),
    "unavailable": ("Устройство недоступно.", "Device unavailable.", "Dispozitiv indisponibil."),
    "unsupported": ("Действие недоступно для этого устройства.", "This device does not support that action.", "Dispozitivul nu acceptă această acțiune."),
    "range": ("Укажите яркость от 1 до 100 %.", "Specify brightness from 1 to 100%.", "Alege luminozitatea între 1 și 100%."),
    "reset": ("Настройки изменены. Проверьте состояние устройства.", "Settings changed. Check the device state.", "Setările s-au schimbat. Verifică starea dispozitivului."),
    "cancel": ("Действие отменено.", "Action cancelled.", "Acțiune anulată."),
    "scene_sent": ("Home Assistant принял сцену «{}».", "Home Assistant accepted scene “{}”.", "Home Assistant a acceptat scena „{}”."),
    "help": ("«Умный дом, включи стол», «Умный дом, яркость стол 40%» или «Умный дом, сцена Вечер».",
             "Try “Smart home, turn on desk”, “Smart home, set desk to 40%” or “Smart home, scene Evening”.",
             "Spune „Acasă, aprinde birou”, „Acasă, setează birou la 40%” sau „Acasă, scena Seară”."),
    "on": ("Включить", "Turn on", "Pornește"),
    "off": ("Выключить", "Turn off", "Oprește"),
    "scene": ("Активировать сцену", "Activate scene", "Activează scena"),
    "dim": ("Яркость", "Brightness", "Luminozitate"),
    "is_on": ("включено", "on", "pornit"),
    "is_off": ("выключено", "off", "oprit"),
    "ready": ("сцена доступна", "scene available", "scenă disponibilă"),
}


def words(code, language, *args):
    return _tr3(*_TEXT[code], language).format(*args)


def describe(device, language):
    if not device.available:
        return f"{device.name} · {words('unavailable', language)}"
    code = "ready" if device.domain == "scene" else "is_" + device.state
    level = f" · {device.brightness}%" if device.state == "on" and device.dimmable and device.brightness is not None else ""
    return f"{device.name} · {words(code, language)}{level}"


def _normal(s):
    return " ".join(s.casefold().translate(str.maketrans("ăâîșşțţё", "aaissttе")).split())


def aliases(text):
    names = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        name, _, key = line.partition("=")
        name, key = _normal(name), key.strip()
        if not name or len(name) > 80 or name in names or not supported(key):
            raise HomeError("bad_alias")
        names[name] = key
    return names


def resolve(devices, target, names):
    target = _normal(target)
    if supported(target):
        if target not in devices:
            raise HomeError("missing")
        return devices[target]
    matches = {key for key, device in devices.items() if _normal(device.name) == target}
    if target in names:
        matches.add(names[target])
    if len(matches) > 1:
        raise HomeError("ambiguous")
    if not matches or not matches <= devices.keys():
        raise HomeError("missing")
    return devices[matches.pop()]


_VERBS = {
    "status": r"статус|состояние|проверь|status(?: of)?|check|stare(?:a)?|verifica",
    "scene": r"(?:включи |активируй )?сцен[ау]|(?:activate )?scene|(?:activeaza |porneste )?scena",
    "on": r"включи|зажги|turn on|switch on|aprinde|porneste",
    "off": r"выключи|отключи|погаси|turn off|switch off|stinge|opreste",
}


def home_request(text, prefix="Jarvis"):
    from luxai.fast_intents import strip_wake_name
    if not isinstance(text, str) or len(text) > 450 or "\n" in text or "\r" in text:
        return None
    body = _normal(strip_wake_name(text.strip(), prefix, strip_trailing=False)).strip(" .?!")
    short = body.startswith(("acasa ", "acasa,", "acasa:")) or body == "acasa"
    body, count = re.subn(r"^(?:умный дом|smart home|casa inteligenta|acasa)(?:[ ,:]+|$)", "", body, count=1)
    if not count:
        return None
    if body in ("список", "устройства", "покажи устройства", "devices", "list devices", "dispozitive", "arata dispozitivele"):
        return "list", "", None
    dim = re.fullmatch(r"(?:яркость|установи яркость|set|brightness|seteaza|luminozitate) (.+?) "
                       r"(?:(?:на|to|la) )?([0-9]{1,3})\s*(?:%|процент(?:ов|а)?|percent|la suta)?", body)
    if dim:
        return "dim", dim[1], int(dim[2])
    for action, verb in _VERBS.items():
        match = re.fullmatch(f"(?:{verb}) (.+)", body)
        if match:
            return action, match[1], None
    return None if short else ("help", "", None)
