#!/usr/bin/env python3
"""Сповіщення застосунку — перевірка на емуляторі. Людям нічого не надсилає.

    python3 scripts/alerts-check.py <застосунок.apk> <тека знімків>

Дотики справжні (adb), сайт — живий:
1. Меню → «Налаштувати сповіщення»: вмикає всі чотири перемикачі й дає дозвіл Android. Google має підтвердити підписку на
   кожну тему — отже, ключі Firebase у цій збірці справні.
2. Застосунок закрито, його процесу немає, і приходить «почався ефір» — ті самі дані, що шле сайт (lib/fcm.ts), але лише
   цьому емуляторові. Сповіщення має з'явитися, а дотик до нього — відкрити «Прямий ефір».
3. Так само проповідь, новина й відео: застосунок «забуває» найсвіжіший запис сайту, і сигнал сайту має його показати.
4. Перемикачі вимкнено — Google підтверджує відписку.

Самої доставки від Google на телефон тут немає: її видно лише на справжній трансляції чи новому записі.
Повідомлення застосункові віддає система, тож потрібен adb root — емулятор з образом google_apis (не Google Play).
"""
import base64
import json
import re
import shlex
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET

from phone import APP, adb, begin, check, find, finish, menu_item, nodes, shell, shot, tap, until

SWITCHES = {  # тема Firebase → перемикач
    "live": "Початок прямої трансляції",
    "news": "Нові новини, статті й фото",
    "videos": "Нові відео",
    "sermons": "Нові проповіді (аудіо)",
}
MEMORY = f"/data/data/{APP}/shared_prefs/content_alerts.xml"  # які записи застосунок уже бачив (ContentAlerts.kt)


def subscribed():
    """Теми, на які застосунок підписаний: остання дія з кожною, яку підтвердив Google, — з журналу бібліотеки Firebase."""
    done = re.findall(r"(Subscribe to|Unsubscribe from) topic: (\w+) succeeded", shell("logcat -d -s FirebaseMessaging:D"))
    last = {topic: action == "Subscribe to" for action, topic in done}
    return {topic for topic, on in last.items() if on}


def agreed(topics):
    """Дочекатися, щоб Google підтвердив саме ці теми. Після невдачі бібліотека чекає дедалі довше — відкриваємо застосунок
    знову, як людина: тоді вона пробує одразу."""
    for _ in range(4):
        if until(lambda: subscribed() == topics, 120):
            return True
        shell(f"am force-stop {APP}; am start -W -n {APP}/.MainActivity")
    for line in shell("logcat -d -s FirebaseMessaging:D FirebaseInstallations:D").splitlines()[-12:]:
        print("   ", re.sub(r"[\w:-]{24,}", "…", line)[:200])
    return False


def turn(title, on, ask=False):
    """Перевести перемикач у потрібне положення дотиком. На перший Android питає дозволу."""

    def state():
        return next((node for node in nodes() if node[0].startswith(title)), None)

    until(state, 30)
    now = state()
    if now and now[4] != on:
        tap(now)
        allow = ask and find("Allow|Дозволити|Разрешить", 20)
        if allow:
            shot("1-дозвіл")
            tap(allow)
    return until(lambda: (state() or [None] * 5)[4] == on, 20)


def settings():
    """Меню → «Налаштувати сповіщення»."""
    row = menu_item("Налаштувати сповіщення.*")
    if row:
        tap(row)
    return check("екран сповіщень відкрився", bool(row and find(SWITCHES["live"] + ".*", 30)))


def asleep():
    """Застосунок закрито, і система давно прибрала його процес — будити його має саме повідомлення."""
    shell("input keyevent 3")
    time.sleep(3)
    shell(f"am kill {APP}")
    if not until(lambda: not shell(f"pidof {APP}").strip(), 5):
        shell(f"kill -9 $(pidof {APP})")
    return until(lambda: not shell(f"pidof {APP}").strip(), 10)


def push(**data):
    """Повідомлення з даними сайту — у ту саму точку застосунку, куди його приносять служби Google."""
    extras = " ".join(f"--es {key} {shlex.quote(value)}" for key, value in data.items())
    shell(f"am broadcast -a com.google.android.c2dm.intent.RECEIVE -n {APP}/com.google.firebase.iid.FirebaseInstanceIdReceiver {extras}")


def notice(number):
    """Сповіщення застосунку в шторці: (заголовок, текст); None — немає."""
    for record in shell("dumpsys notification --noredact").split("NotificationRecord(")[1:]:
        if f"|{APP}|{number}|" in record.split("\n")[0]:
            return tuple((re.search(rf"android\.{key}=\w+ \((.*)\)", record) or ("", ""))[1] for key in ("title", "text"))
    return None


def arrives(name, number, title, text, page):
    """Сповіщення з'явилося таким, як треба, а дотик до нього відкриває потрібну сторінку: на ній є всі написи з page.

    Написи однієї картки Android віддає одним рядком («19 грудня 2026⏎Назва»), тож назва буває не на початку."""
    asked = time.time()
    until(lambda: notice(number), 60)
    got = notice(number)
    check(f"{name}: сповіщення з'явилось", got == (title, text), f"за {time.time() - asked:.0f} с" if got == (title, text) else f"у шторці {got}")
    if not got:
        return
    shell("cmd statusbar expand-notifications")
    line = find(re.escape(title), 20)
    shot(f"{name}-1-шторка")
    if line:
        tap(line)
    check(f"{name}: дотик відкриває сторінку", bool(line and all(find(label, 90) for label in page)))
    time.sleep(3)  # зображення сторінки ще вантажаться
    shot(f"{name}-2-сторінка")


def newest(kind):
    """Найсвіжіший запис розділу на сайті: (ключ у пам'яті застосунку, заголовок сповіщення, його текст, назва)."""
    ask = urllib.request.Request("https://baptist.com.ua/api/app/v1/latest", headers={"User-Agent": "VidrodzhenniaApp/1.0 (check)"})
    with urllib.request.urlopen(ask, timeout=30) as answer:
        one = next(record for record in json.load(answer)[kind] if not record.get("live"))
    title = one["title"]
    if kind == "sermons":
        return str(one["id"]), "Нова проповідь", f"{title} — {one['preacher']}" if one.get("preacher") else title, title
    if kind == "videos":
        return one["id"], "Нове відео", title, title
    return one["slug"], {"article": "Нова стаття", "photo": "Нові фото"}.get(one.get("kind"), "Новина"), title, title


def forget(kind, key):
    """Стерти запис із пам'яті застосунку — наче на сайті він щойно з'явився. Застосунок у цей час не працює."""
    memory = ET.fromstring(shell(f"cat {MEMORY}"))
    seen = memory.find(f"string[@name='seen_{kind}']")
    keys = seen.text.split("\n") if seen is not None and seen.text else []
    if key not in keys:
        return False
    seen.text = "\n".join(k for k in keys if k != key)
    # Тим самим файлом, а не новим: інакше застосунок не мав би на нього прав.
    shell(f"echo {base64.b64encode(ET.tostring(memory)).decode()} | base64 -d > {MEMORY}")
    return True


adb("root")
if not until(lambda: shell("id -u").strip() == "0", 30):
    sys.exit("потрібен емулятор з adb root — образ google_apis")
begin(sys.argv[1], sys.argv[2], ("-r",))  # без «-g»: дозвіл на сповіщення дає людина
shell("setprop log.tag.FirebaseMessaging DEBUG")  # інакше бібліотека Google про підписки мовчить

# ── Увімкнути ──
if settings():
    for topic, title in SWITCHES.items():
        check(f"«{title}»: увімкнулось", turn(title, True, ask=topic == "live"))
    shot("2-увімкнено")
    asked = time.time()
    ready = agreed(set(SWITCHES))
    check("Google підтвердив підписку на всі чотири теми", ready, f"за {time.time() - asked:.0f} с" if ready else f"лише {subscribed() or 'жодної'}")

    # ── Почався ефір ──
    check("ефір: застосунок закрито, процесу немає", asleep())
    push(kind="live", live=json.dumps({"id": "check", "title": "Перевірка на емуляторі"}, ensure_ascii=False))
    arrives("ефір", 7001, "Почалася пряма трансляція", "Перевірка на емуляторі", ["Прямий ефір", ".*Щойно ефір почнеться.*"])

    # ── Нове на сайті ──
    # У новини кнопки немає; на головній її назва теж є, але в картці з початком тексту — на самій сторінці лише дата й назва.
    for name, kind, number, more in (
        ("проповідь", "sermons", 7203, (".*", "Слухати")),
        ("новина", "news", 7201, ("",)),
        ("відео", "videos", 7202, (".*", "Відкрити в YouTube")),
    ):
        key, title, text, own = newest(kind)
        if check(f"{name}: застосунок закрито, найсвіжіший запис «забуто»", asleep() and forget(kind, key)):
            push(kind=kind)
            arrives(name, number, title, text, [rf"([^\n]*\n)?{re.escape(own)}{more[0]}", *more[1:]])

    # ── Вимкнути ──
    if settings():
        for title in SWITCHES.values():
            check(f"«{title}»: вимкнулось", turn(title, False))
        check("Google підтвердив відписку", agreed(set()))

finish("сповіщення застосунку працюють")
