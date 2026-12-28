"""Телефон або емулятор, підключений до adb: дотики, написи на екрані, знімки. Спільне для player-check.py і alerts-check.py.

Потрібен adb (у PATH або ANDROID_HOME/platform-tools).
"""
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

APP = "ua.com.baptist.church"
ADB = next((p for p in [os.path.join(os.environ.get("ANDROID_HOME", ""), "platform-tools", "adb")] if os.path.exists(p)), "adb")
shots = Path(".")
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
    """Знімок екрана — у теку, задану в begin()."""
    done = subprocess.run([ADB, "exec-out", "screencap", "-p"], capture_output=True, timeout=60)
    (shots / f"{name}.png").write_bytes(done.stdout)


def nodes():
    """Усе, що є на екрані: [(напис, x, y, клас, ввімкнено)] — центри. Поки екран рухається, опису немає — тоді порожньо."""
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
            label = node.get("text") or node.get("content-desc") or ""
            out.append((label, (x1 + x2) // 2, (y1 + y2) // 2, node.get("class", ""), node.get("checked") == "true"))
    # Повільний емулятор: «Pixel Launcher isn't responding» накриває наш застосунок — чуже вікно закриваємо. Про сам
    # застосунок таке вікно лишається: далі перевірка не пройде, і воно буде на знімку.
    frozen = next((n[0] for n in out if re.fullmatch(r".+ (isn.t responding|keeps stopping)", n[0]) and not n[0].startswith(("Відродження", "Возрождение", "Revival"))), None)
    close = frozen and next((n for n in out if n[0] == "Close app"), None)
    if close:
        print(f"  (закрито системне вікно: {frozen})", flush=True)
        shell(f"input tap {close[1]} {close[2]}")
        time.sleep(2)
        return nodes()
    return out


def screen():
    """Написи на екрані: [(текст, x, y, клас)]."""
    return [node[:4] for node in nodes()]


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


def until(test, wait):
    end = time.time() + wait
    while time.time() < end:
        if test():
            return True
        time.sleep(1)
    return False


def menu_button():
    """«Меню» — крайній правий значок угорі (підпис значка Android тут не віддає)."""
    top = [n for n in screen() if n[3].endswith("Button") and n[2] < 300]
    return max(top, key=lambda n: n[1]) if top else None


def menu_item(pattern):
    """Застосунок наново → «Меню» → пункт, до якого, буває, треба прогорнути. Сам пункт ще не натиснуто."""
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
    item = None
    for _ in range(8):
        item = find(pattern, 3)
        if item:
            break
        shell("input swipe 500 1500 500 700 300")
    check(f"у меню є «{pattern.removesuffix('.*')}»", bool(item))
    return item


def begin(apk, folder, options=("-r", "-g")):
    """Встановити застосунок («-» — уже стоїть) і підготувати телефон. Повертає версію: (1, 0, 19)."""
    global shots
    shots = Path(folder)
    shots.mkdir(parents=True, exist_ok=True)
    if apk != "-":
        print(adb("install", *options, apk, timeout=300).strip())
    version = re.search(r"versionName=(\d+)\.(\d+)\.(\d+)", shell(f"dumpsys package {APP}"))
    if not version:
        sys.exit("застосунок не встановлено")
    print("версія застосунку", ".".join(version.groups()))
    shell(f"cmd locale set-app-locales {APP} --user 0 --locales uk-UA")
    shell("settings put system screen_off_timeout 600000; input keyevent 82")
    shell("logcat -c")
    shell(f"am force-stop {APP}")
    return tuple(map(int, version.groups()))


def crashes(log):
    """Рядки журналу про падіння самого застосунку: інколи падає й uiautomator («FATAL EXCEPTION: UiAutomation») — це не він."""
    return [line for line in log.splitlines() if f"Process: {APP}" in line or "Unhandled" in line or f"ANR in {APP}" in line]


def finish(done):
    """Чи не падав застосунок — і підсумок усієї перевірки."""
    crash = crashes(shell("logcat -d -s AndroidRuntime:E flutter:E ActivityManager:E"))
    check("застосунок не падав", not crash, " | ".join(crash[:3]))
    print("✗ не пройшло: " + "; ".join(failed) if failed else f"✓ {done}")
    sys.exit(1 if failed else 0)
