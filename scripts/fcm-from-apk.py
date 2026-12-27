#!/usr/bin/env python3
"""Налаштування миттєвих сповіщень (Firebase) — з уже випущеного APK.

Збірці потрібні чотири значення з google-services.json (android/app/build.gradle.kts). Секретом вони не є: лежать рядками
fcm_* у кожному випущеному APK. Тож збірка на GitHub бере їх звідти, і сам файл туди завантажувати не треба.

    python3 scripts/fcm-from-apk.py <випущений.apk> <тека>      →  <тека>/google-services.json

aapt2 — з ANDROID_HOME (build-tools) або зі змінної AAPT2.
"""
import glob
import json
import os
import re
import subprocess
import sys
from pathlib import Path

apk, folder = sys.argv[1], Path(sys.argv[2])
tools = sorted(glob.glob(os.path.join(os.environ.get("ANDROID_HOME", ""), "build-tools", "*", "aapt2")))
aapt2 = os.environ.get("AAPT2") or (tools[-1] if tools else "aapt2")
dump = subprocess.run([aapt2, "dump", "resources", apk], capture_output=True, text=True, check=True).stdout
value = dict(re.findall(r'string/(fcm_\w+)\n\s*\(\) "([^"]*)"', dump))
try:
    config = {
        "project_info": {"project_id": value["fcm_project_id"], "project_number": value["fcm_sender_id"]},
        "client": [
            {
                "client_info": {"mobilesdk_app_id": value["fcm_app_id"], "android_client_info": {"package_name": "ua.com.baptist.church"}},
                "api_key": [{"current_key": value["fcm_api_key"]}],
            }
        ],
    }
except KeyError as missing:
    sys.exit(f"У {apk} немає {missing} — миттєвих сповіщень у ньому не було.")
folder.mkdir(parents=True, exist_ok=True)
(folder / "google-services.json").write_text(json.dumps(config))
print("Налаштування сповіщень узято з", os.path.basename(apk))
