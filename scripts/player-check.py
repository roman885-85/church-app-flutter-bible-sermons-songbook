#!/usr/bin/env python3
"""Програвач нот у застосунку — перевірка на емуляторі або телефоні, підключеному кабелем (налагодження через USB).

    python3 scripts/player-check.py <застосунок.apk> <тека знімків>
    python3 scripts/player-check.py - <тека знімків>                  — застосунок уже встановлено

Дотики справжні (adb), сайт — живий. Відкриває «Мінус» пісні 5 і твір із розділу «Ноти», натискає «Грати» й дивиться: чи йде
час, чи грає звук, чи не гасне екран (а на паузі — гасне), чи відкривається колонка інструментів, чи віддає файл «Поділитися».
Знімки кожного кроку — у теку. Потрібен adb (у PATH або ANDROID_HOME/platform-tools).
"""
import os
import re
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


def player(name, files):
    """Сторінку програвача відкрито: зіграти, зупинити, відкрити інструменти, віддати файл."""
    play = find("Грати", 120)
    shot(f"{name}-1-відкрито")
    if not check(f"{name}: програвач відкрився", bool(play)):
        return
    tap(play)
    check(f"{name}: «Грати» — звук пішов", until(sounding, 90))
    check(f"{name}: екран не гасне, поки грає", until(awake, 15))
    time.sleep(15)
    shot(f"{name}-2-грає")
    # Та сама кнопка — «Пауза». Поки грає, екран рухається, і написів система не віддає.
    tap(play)
    check(f"{name}: на паузі екран гасне, як завжди", until(lambda: not awake(), 10))
    clock = find(r"\d+:\d\d", 20)
    seconds = sum(int(part) * weight for part, weight in zip(clock[0].split(":"), (60, 1))) if clock else 0
    check(f"{name}: музика йшла", seconds >= 4, clock[0] if clock else "часу не видно")
    shot(f"{name}-3-пауза")
    if not files:
        return
    press("Інструменти|.*колонку з інструментами.*", 20, f"{name}: кнопка інструментів")
    check(f"{name}: колонка з інструментами відкрилась", bool(find("Темп", 15)))
    shot(f"{name}-4-інструменти")
    press("Закрити", 15, f"{name}: колонка закривається")
    midi = None
    for _ in range(12):
        midi = find("MIDI", 2)
        if midi:
            break
        shell("input keyevent 93")  # сторінка вниз
    if check(f"{name}: «Забрати ноти» є", bool(midi)):
        shot(f"{name}-5-файли")
        tap(midi)
        share = until(lambda: re.search(r"(Resumed|mFocusedApp|mCurrentFocus).*(hooser|ntentresolver|esolverActivity)", shell("dumpsys activity activities; dumpsys window")), 30)
        shot(f"{name}-6-поділитися")
        check(f"{name}: MIDI віддано — відкрилось «Поділитися»", bool(share))
        shell("input keyevent 4")
        time.sleep(1)


if apk != "-":
    print(adb("install", "-r", "-g", apk, timeout=300).strip())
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
    shell("input text 5; input keyevent 66")
    press("Мінус", 60, "пісня 5: кнопка «Мінус»")
    player("пісня", files=True)
    shell("input keyevent 4")
    check("після виходу звук стих", until(lambda: not sounding(), 15))
    check("після виходу екран гасне, як завжди", not awake())

# ── Розділ «Ноти» ──
shell(f"am force-stop {APP}")
shell(f"am start -W -n {APP}/.MainActivity")

def menu_button():
    """«Меню» — крайній правий значок угорі (підпис значка Android тут не віддає)."""
    top = [n for n in screen() if n[3].endswith("Button") and n[2] < 300]
    return max(top, key=lambda n: n[1]) if top else None


button = None
until(lambda: globals().update(button=menu_button()) or button, 60)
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
if check("у меню є «Ноти»", bool(notes)):
    tap(notes)
    field = press(r".*", 60, "пошук нот", "EditText")
    shell("input text Great%sand%sMighty%sWonder")
    press("A Great and Mighty Wonder.*", 60, "твір знайшовся")
    press("Грати ноти", 60, "кнопка «Грати ноти»")
    player("ноти", files=False)

crash = [line for line in shell("logcat -d -s AndroidRuntime:E flutter:E").splitlines() if "FATAL" in line or "Unhandled" in line]
check("застосунок не падав", not crash, " | ".join(crash[:3]))
print("✗ не пройшло: " + "; ".join(failed) if failed else "✓ програвач застосунку працює")
sys.exit(1 if failed else 0)
