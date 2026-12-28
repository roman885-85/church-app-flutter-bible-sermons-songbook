#!/usr/bin/env python3
"""Програвач нот у застосунку — перевірка на емуляторі або телефоні, підключеному кабелем (налагодження через USB).

    python3 scripts/player-check.py <застосунок.apk> <тека знімків>
    python3 scripts/player-check.py - <тека знімків>                  — застосунок уже встановлено

Дотики справжні (adb), сайт — живий. Відкриває «Мінус» пісні 5 і твір із розділу «Ноти», натискає «Грати» й дивиться: чи йде
час, чи грає звук, чи не гасне екран (а на паузі — гасне), чи відкривається колонка інструментів, чи віддає файл «Поділитися»
(MIDI, MP3 цілого твору, PDF).
У застосунку до 1.0.19 програвач є лише в піснях, а екрана й файлів він не чіпає — там перевіряє тільки гру.
Знімки кожного кроку — у теку. Потрібен adb (у PATH або ANDROID_HOME/platform-tools).
"""
import os
import re
import struct
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

APP = "ua.com.baptist.church"
apk, shots = sys.argv[1], Path(sys.argv[2])
shots.mkdir(parents=True, exist_ok=True)
ADB = next((p for p in [os.path.join(os.environ.get("ANDROID_HOME", ""), "platform-tools", "adb")] if os.path.exists(p)), "adb")
failed = []


def adb(*args, timeout=60):
    done = subprocess.run([ADB, *args], capture_output=True, timeout=timeout)
    return done.stdout.decode("utf-8", "replace")


def shell(command, timeout=60):
    return adb("shell", command, timeout=timeout)


def check(name, ok, extra=""):
    print(("✓" if ok else "✗"), name + (f" — {extra}" if extra else ""), flush=True)
    if not ok:
        failed.append(name)
    return ok


def shot(name):
    done = subprocess.run([ADB, "exec-out", "screencap", "-p"], capture_output=True, timeout=60)
    (shots / f"{name}.png").write_bytes(done.stdout)


def screen():
    """Написи на екрані: [(текст, x, y, клас)] — центри. Поки екран рухається, опису немає — тоді порожньо."""
    shell("rm -f /sdcard/ui.xml; uiautomator dump /sdcard/ui.xml", timeout=40)
    text = adb("exec-out", "cat", "/sdcard/ui.xml")
    try:
        root = ET.fromstring(text[text.index("<") :])
    except (ValueError, ET.ParseError):
        return []
    out = []
    for node in root.iter("node"):
        x1, y1, x2, y2 = map(int, re.findall(r"-?\d+", node.get("bounds", "[0,0][0,0]")))
        if x2 > x1 and y2 > y1:
            out.append((node.get("text") or node.get("content-desc") or "", (x1 + x2) // 2, (y1 + y2) // 2, node.get("class", "")))
    # Повільний емулятор: «Pixel Launcher isn't responding» накриває наш застосунок — чуже вікно закриваємо. Про сам
    # застосунок таке вікно лишається: далі перевірка не пройде, і воно буде на знімку.
    frozen = next((n[0] for n in out if re.fullmatch(r".+ (isn.t responding|keeps stopping)", n[0]) and not n[0].startswith(("Відродження", "Возрождение", "Revival"))), None)
    close = frozen and next((n for n in out if n[0] == "Close app"), None)
    if close:
        print(f"  (закрито системне вікно: {frozen})", flush=True)
        shell(f"input tap {close[1]} {close[2]}")
        time.sleep(2)
        return screen()
    return out


def find(pattern, wait=30, cls=None):
    """Перший напис, що весь відповідає виразові; чекає до wait секунд."""
    until = time.time() + wait
    while True:
        for text, x, y, kind in screen():
            if (cls is None or kind.endswith(cls)) and re.fullmatch(pattern, text, re.S):
                return text, x, y
        if time.time() > until:
            return None
        time.sleep(1)


def tap(what):
    shell(f"input tap {what[1]} {what[2]}")


def light(x, y):
    """Чи світла точка екрана: поки програвач вантажить записи («Звук… 30%»), його кнопка бліда, грає чи чекає — темна.
    Знімком, а не написом: поки щось рухається, написів система не віддає."""
    raw = subprocess.run([ADB, "exec-out", "screencap"], capture_output=True, timeout=60).stdout
    width, height = struct.unpack("<II", raw[:8])
    at = len(raw) - (height - y) * width * 4 + x * 4
    return sum(raw[at : at + 3]) > 300


def press(pattern, wait=30, name=None, cls=None):
    found = find(pattern, wait, cls)
    check(name or f"є «{pattern}»", bool(found))
    if not found:
        shot(f"немає-{len(failed)}")
        sys.exit("далі не пройти: " + "; ".join(failed))
    tap(found)
    return found


def awake():
    """Чи просить вікно застосунку не гасити екран."""
    windows = shell("dumpsys window windows")
    return any("KEEP_SCREEN_ON" in part for part in re.split(r"\n\s*Window #", windows) if f"{APP}/" in part.split("\n")[0])


def sounding():
    """Чи віддає застосунок звук системі."""
    uid = re.search(r"uid:(\d+)", shell(f"cmd package list packages -U {APP}"))
    return bool(uid) and any(f"u/pid:{uid[1]}/" in line and "state:started" in line for line in shell("dumpsys audio").splitlines())


def until(test, wait):
    end = time.time() + wait
    while time.time() < end:
        if test():
            return True
        time.sleep(1)
    return False


TOOLS = "Інструменти|.*колонку з інструментами.*"


def scroll_to(pattern, wait=2):
    """Напис, до якого треба прогорнути сторінку, — від самого верху."""
    shell("input keyevent 122")  # на початок сторінки
    for _ in range(15):
        found = find(pattern, wait)
        if found and found[2] < 2150:  # не під самим краєм екрана
            return found
        shell("input keyevent 93")  # сторінка вниз
    return found


def player(name, tools=False, file=None):
    """Сторінку програвача відкрито: зіграти, зупинити, відкрити інструменти, віддати файл."""
    find("Грати|Редагувати", 120)
    shot(f"{name}-1-відкрито")
    # Поки це пишеться, сторінка ще росте, і кнопка поїхала б з-під пальця.
    until(lambda: find("Готую синтезатор.*|Малю(ю|ємо) ноти.*", 0) is None, 90)
    # Кнопка саме цього програвача: до нього сторінка нот ABC показує простіший, зі своїм «Грати».
    play = scroll_to(TOOLS, 5) and find("Грати", 20)
    if not check(f"{name}: програвач відкрився", bool(play)):
        return
    pressed = time.time()
    tap(play)
    if NEW:
        check(f"{name}: екран не гасне, поки грає", until(awake, 15))
    # Кнопка темна («Грати») → бліда (вантажить записи, «Готуємо…») → темна («Пауза»: грає). Емулятор повільний: сторінка
    # ще домальовує ноти, і бліднути кнопка починає за кілька секунд — тож чекаємо й на це, інакше натиснули б зарано.
    edge = (play[1] - 60, play[2] + 38)  # край кнопки, поза значком і написом
    until(lambda: light(*edge), 25)
    ready = until(lambda: not light(*edge) and not light(*edge), 180)
    waited = time.time() - pressed
    check(f"{name}: записи завантажились, музика пішла", ready and until(sounding, 15), f"за {waited:.0f} с")
    time.sleep(12)
    shot(f"{name}-2-грає")
    # Та сама кнопка — тепер «Пауза».
    tap(play)
    if NEW:
        check(f"{name}: на паузі екран гасне, як завжди", until(lambda: not awake(), 20))
    check(f"{name}: «Пауза» спинила музику", bool(find("Грати", 30)))
    # Годинник під самою кнопкою: на сторінці нот ABC вище стоїть ще один програвач, зі своїм «0:00».
    clock = min((n for n in screen() if re.fullmatch(r"\d+:\d\d", n[0]) and n[2] > play[2] and n[1] < 540), key=lambda n: n[2], default=None)
    seconds = sum(int(part) * weight for part, weight in zip(clock[0].split(":"), (60, 1))) if clock else 0
    check(f"{name}: музика йшла, поки грала", 8 <= seconds <= 40, clock[0] if clock else "часу не видно")
    shot(f"{name}-3-пауза")
    if tools:
        press(TOOLS, 20, f"{name}: кнопка інструментів")
        check(f"{name}: колонка з інструментами відкрилась", bool(find("Темп", 15)))
        shot(f"{name}-4-інструменти")
        press("Закрити", 15, f"{name}: колонка закривається")
    if not file:
        return
    button = scroll_to(file)
    if check(f"{name}: кнопка «{file}» є", bool(button)):
        shot(f"{name}-5-файли")
        tap(button)
        # MP3 — вся музика наперед: на емуляторі це хвилини.
        asked = time.time()
        if file == "MP3":
            check(f"{name}: екран не гасне, поки готується MP3", until(awake, 60))
        share = until(lambda: re.search(r"(Resumed|mFocusedApp|mCurrentFocus).*(hooser|ntentresolver|esolverActivity)", shell("dumpsys activity activities; dumpsys window")), 900 if file == "MP3" else 60)
        time.sleep(3)  # вікно ще виїжджає
        shot(f"{name}-6-поділитися")
        check(f"{name}: {file} віддано — відкрилось «Поділитися»", bool(share), f"за {time.time() - asked:.0f} с")
        shell("input keyevent 4")
        time.sleep(1)


if apk != "-":
    print(adb("install", "-r", "-g", apk, timeout=300).strip())
version = re.search(r"versionName=(\d+)\.(\d+)\.(\d+)", shell(f"dumpsys package {APP}"))
if not version:
    sys.exit("застосунок не встановлено")
print("версія застосунку", ".".join(version.groups()))
NEW = tuple(map(int, version.groups())) >= (1, 0, 19)  # «Грати ноти», екран, файли через «Поділитися»
shell(f"cmd locale set-app-locales {APP} --user 0 --locales uk-UA")
shell("settings put system screen_off_timeout 600000; input keyevent 82")
shell("logcat -c")
shell(f"am force-stop {APP}")

# ── «Мінус» пісні ──
shell(f"am start -W -a android.intent.action.VIEW -n {APP}/.MainActivity --es open tab:songbook")
field = find(r".*", 120, "EditText")
shot("0-пісенник")
check("пісенник відкрився", bool(field))
if field:
    # Перший запуск завантажує збірник на телефон.
    until(lambda: find("Завантажую пісенник.*|Відкриваю пісенник.*", 1) is None, 180)
    tap(find(r".*", 30, "EditText") or field)
    time.sleep(1)
    shell("input text 5")
    song = find(r".*О Спаситель! Благодать.*", 60)
    shell("input keyevent 66")
    # Повільний емулятор інколи губить «Enter» — тоді пісню відкриваємо дотиком, як людина.
    if song and not find("Мінус", 20):
        tap(song)
    press("Мінус", 60, "пісня 5: кнопка «Мінус»")
    player("пісня", tools=True, file="MIDI" if NEW else None)
    shell("input keyevent 4")
    check("після виходу звук стих", until(lambda: not sounding(), 15))
    check("після виходу екран гасне, як завжди", not awake())


def menu_button():
    """«Меню» — крайній правий значок угорі (підпис значка Android тут не віддає)."""
    top = [n for n in screen() if n[3].endswith("Button") and n[2] < 300]
    return max(top, key=lambda n: n[1]) if top else None


def open_notes():
    """Меню → «Ноти»."""
    shell(f"am force-stop {APP}")
    shell(f"am start -W -n {APP}/.MainActivity")
    button = None
    end = time.time() + 60
    while not button and time.time() < end:
        button = menu_button()
    if check("кнопка меню є", bool(button)):
        tap(button)
        time.sleep(2)
    shot("7-меню")
    notes = None
    for _ in range(8):
        notes = find("Ноти", 3)
        if notes:
            break
        shell("input swipe 500 1500 500 700 300")
    check("у меню є «Ноти»", bool(notes))
    return notes


# ── Розділ «Ноти» ──
notes = open_notes() if NEW else None
if notes:
    tap(notes)
    field = press(r".*", 60, "пошук нот", "EditText")
    shell("input text Great%sand%sMighty%sWonder")
    press("A Great and Mighty Wonder.*", 60, "твір знайшовся")
    press("Грати ноти", 60, "кнопка «Грати ноти»")
    player("ноти", file="MP3")

    # Твір, у якого є лише ноти ABC: сторінка інша, програвач той самий, файл — PDF саме того, що на екрані.
    shell("input keyevent 4")
    time.sleep(2)
    shell("input keyevent 4")
    field = press(r".*", 30, "назад до пошуку нот", "EditText")
    shell("input keyevent 123; input keyevent " + "67 " * 30)
    shell("input text Come,%sThou%sAlmighty")
    press("Come, Thou Almighty King.*", 60, "твір з нотами ABC знайшовся")
    press("Грати ноти", 60, "ABC: кнопка «Грати ноти»")
    player("ABC", tools=True, file="PDF")

def crashes(log):
    """Рядки журналу про падіння самого застосунку: інколи падає й uiautomator («FATAL EXCEPTION: UiAutomation») — це не він."""
    return [line for line in log.splitlines() if f"Process: {APP}" in line or "Unhandled" in line or f"ANR in {APP}" in line]


crash = crashes(shell("logcat -d -s AndroidRuntime:E flutter:E ActivityManager:E"))
check("застосунок не падав", not crash, " | ".join(crash[:3]))
print("✗ не пройшло: " + "; ".join(failed) if failed else "✓ програвач застосунку працює")
sys.exit(1 if failed else 0)
