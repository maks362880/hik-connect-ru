#!/usr/bin/env python3
"""
hik_cloud_check.py — диагностика Hikvision-камеры: к какому облаку она подключена,
какой регион/сервер прописан, и можно ли переключить её на глобальный кластер.

Использование:
    python3 hik_cloud_check.py --host 192.168.1.64 --user admin --pass 12345
    python3 hik_cloud_check.py --host 192.168.1.64 --user admin --pass 12345 --set-cloud litedev.hik-connectru.com
    python3 hik_cloud_check.py --host 192.168.1.64 --user admin --pass 12345 --verify-code 12345abcd

Требуется: pip install requests
"""
import argparse
import sys
import requests
from requests.auth import HTTPBasicAuth

BASE = "/ISAPI"


def _req(host, user, pwd, path, method="GET", data=None, timeout=8):
    url = f"http://{host}{BASE}{path}"
    r = requests.request(method, url, auth=HTTPBasicAuth(user, pwd), data=data, timeout=timeout,
                         headers={"Content-Type": "application/json"})
    r.raise_for_status()
    return r


def get_info(host, user, pwd):
    out = {}
    try:
        j = _req(host, user, pwd, "/System/deviceInfo").json()
        out["model"] = j.get("deviceName") or j.get("model")
        out["serial"] = j.get("serialNumber")
        out["firmware"] = j.get("firmwareVersion")
        out["hardware"] = j.get("hardwareVersion")
    except Exception as e:
        out["deviceInfo_error"] = str(e)
    try:
        j = _req(host, user, pwd, "/System/Network/Integrate").json()
        out["integrate"] = j
    except Exception as e:
        out["integrate_error"] = str(e)
    try:
        j = _req(host, user, pwd, "/System/Network/AdvancedPlatformAccess").json()
        out["platformAccess"] = j
    except Exception as e:
        out["platformAccess_error"] = str(e)
    try:
        j = _req(host, user, pwd, "/System/Network/Interfaces").json()
        out["interfaces"] = j
    except Exception as e:
        out["interfaces_error"] = str(e)
    return out


def dump_platform_access(info):
    pa = info.get("platformAccess") or {}
    print("\n== Platform Access (облако, к которому подключена камера) ==")
    if not pa:
        print("  эндпоинт недоступен на этой прошивке")
        return
    for k, v in pa.items():
        if k == "ipAddress":
            continue
        if isinstance(v, dict):
            print(f"  {k}:")
            for k2, v2 in v.items():
                if k2 in ("ipAddress",):
                    continue
                print(f"      {k2}: {v2}")
        else:
            print(f"  {k}: {v}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", required=True)
    ap.add_argument("--user", default="admin")
    ap.add_argument("--pass", dest="pwd", default="")
    ap.add_argument("--set-cloud", help="записать Server Address (напр. litedev.hik-connectru.com)")
    ap.add_argument("--verify-code", help="код верификации платформы")
    ap.add_argument("--enable", choices=["true", "false"], default="true")
    args = ap.parse_args()

    info = get_info(args.host, args.user, args.pwd)
    print("== Устройство ==")
    for k in ("model", "serial", "firmware", "hardware"):
        if k in info:
            print(f"  {k}: {info[k]}")
    for k, v in info.items():
        if k.endswith("_error"):
            print(f"  {k}: {v}")

    dump_platform_access(info)

    if args.set_cloud:
        payload = {
            "platformAccess": {
                "enable": args.enable,
                "platformAccessMode": "hikConnect",
                "serverAddress": args.set_cloud,
            }
        }
        if args.verify_code:
            payload["platformAccess"]["verificationCode"] = args.verify_code
        print(f"\n== Записываю serverAddress={args.set_cloud} ==")
        try:
            _req(args.host, args.user, args.pwd, "/System/Network/AdvancedPlatformAccess",
                 method="PUT", data=__import__("json").dumps(payload))
            print("  OK. Перезагрузите камеру и проверьте статус.")
        except Exception as e:
            print("  ОШИБКА:", e)
            sys.exit(2)


if __name__ == "__main__":
    main()
