#!/usr/bin/env python3
"""
hik_probe.py — сборщик данных о камере Hikvision по ISAPI (только стандартная библиотека).

Зачем: агент не всегда имеет сетевой доступ к вашей LAN. Этот скрипт запускается У ВАС на ПК
в той же сети, что и камера, и собирает всё, что нужно для анализа: модель, прошивку, регион,
текущий платформенный доступ (облако) и полный список доступных режимов "平台接入方式".

Запуск (Windows: python, Linux/macOS: python3):
    python hik_probe.py --host 192.168.0.206 --user admin1 --password "ВАШ_ПАРОЛЬ"
    python hik_probe.py --host 192.168.0.206 --user admin1 --password "ВАШ_ПАРОЛЬ" --out report.json

Пароль можно передать и через переменную окружения HIK_PASSWORD, чтобы не светить его в истории.
Скрипт ничего НЕ МЕНЯЕТ на камере — только читает.
"""
import argparse
import base64
import hashlib
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.request

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"

ISAPI_PATHS = [
    "/ISAPI/System/deviceInfo",
    "/ISAPI/System/deviceInfo/capabilities",
    "/ISAPI/System/Network/AdvancedPlatformAccess",
    "/ISAPI/System/Network/AdvancedPlatformAccess/capabilities",
    "/ISAPI/System/Network/AdvancedPlatformAccess/modeList",
    "/ISAPI/System/Network/AdvancedPlatformAccess/platformAccessMode",
    "/ISAPI/System/Network/Integrate",
    "/ISAPI/System/Network/Interfaces",
    "/ISAPI/System/Network/Ezviz/Channels/1",
    "/ISAPI/System/Network/Cloud",
    "/ISAPI/Security/Region",
    "/ISAPI/Security/Language",
    "/ISAPI/ContentMgmt/StorageMgmt",
]

WEB_PAGES = [
    "/doc/page/preview.asp",
    "/doc/page/network.asp",
    "/doc/page/platformAccess.asp",
    "/doc/page/advanced_config.asp",
    "/doc/page/config.asp",
]


def md5(s):
    return hashlib.md5(s.encode("utf-8")).hexdigest()


class Digest:
    """Минимальный HTTP Digest-клиент (Hikvision ISAPI обычно требует Digest)."""

    def __init__(self, user, password):
        self.user = user
        self.password = password
        self.nonce = None
        self.realm = None
        self.qop = None
        self.opaque = None
        self.algorithm = None
        self.nc = 0

    def _parse(self, challenge):
        parts = {}
        for m in re.finditer(r'([a-zA-Z]+)="?([^",]+)"?', challenge):
            parts[m.group(1).lower()] = m.group(2)
        self.realm = parts.get("realm")
        self.nonce = parts.get("nonce")
        self.qop = (parts.get("qop") or "").split(",")[0].strip() or None
        self.opaque = parts.get("opaque")
        self.algorithm = (parts.get("algorithm") or "MD5").upper()

    def header(self, method, uri):
        ha1 = md5(f"{self.user}:{self.realm}:{self.password}")
        ha2 = md5(f"{method}:{uri}")
        if self.algorithm in ("MD5-SESS",):
            ha1 = md5(f"{ha1}:{self.nonce}:{self.nc}")
        if self.qop == "auth":
            self.nc += 1
            nc_val = f"{self.nc:08x}"
            cnonce = md5(os.urandom(8).hex())
            resp = md5(f"{ha1}:{self.nonce}:{nc_val}:{cnonce}:auth:{ha2}")
            return (f'Digest username="{self.user}", realm="{self.realm}", nonce="{self.nonce}", '
                    f'uri="{uri}", qop=auth, nc={nc_val}, cnonce="{cnonce}", '
                    f'response="{resp}", algorithm={self.algorithm}')
        resp = md5(f"{ha1}:{self.nonce}:{ha2}")
        h = (f'Digest username="{self.user}", realm="{self.realm}", nonce="{self.nonce}", '
             f'uri="{uri}", response="{resp}", algorithm={self.algorithm}')
        if self.opaque:
            h += f', opaque="{self.opaque}"'
        return h


def fetch(url, user, password, timeout=8, auth_cache=None):
    """GET c поддержкой Basic и Digest. Возвращает (status, body_text)."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    basic = base64.b64encode(f"{user}:{password}".encode()).decode()
    req.add_header("Authorization", "Basic " + basic)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            return r.status, r.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        if e.code == 401 and auth_cache is not None:
            chal = e.headers.get("WWW-Authenticate", "")
            if "Digest" in chal:
                uri = urllib.parse.urlsplit(url).path or "/"
                auth_cache._parse(chal)
                req2 = urllib.request.Request(url, headers={"User-Agent": UA})
                req2.add_header("Authorization", auth_cache.header("GET", uri))
                try:
                    with urllib.request.urlopen(req2, timeout=timeout, context=ctx) as r:
                        return r.status, r.read().decode("utf-8", "ignore")
                except urllib.error.HTTPError as e2:
                    return e2.code, ""
                except Exception:
                    return 0, ""
        return e.code, ""
    except Exception:
        return 0, ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.0.206")
    ap.add_argument("--user", default="admin")
    ap.add_argument("--password", default=os.environ.get("HIK_PASSWORD", ""))
    ap.add_argument("--scheme", default="http", choices=["http", "https"])
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--out", default="hik_probe_report.json")
    args = ap.parse_args()

    port = args.port or (443 if args.scheme == "https" else 80)
    base = f"{args.scheme}://{args.host}:{port}"
    auth = Digest(args.user, args.password)
    report = {"host": args.host, "base": base, "isapi": {}, "web": {}, "notes": []}

    print(f"Опрашиваю {base} как {args.user} ...\n")
    for p in ISAPI_PATHS:
        st, body = fetch(base + p, args.user, args.password, auth_cache=auth)
        entry = {"status": st}
        if st == 200 and body:
            try:
                entry["json"] = json.loads(body)
            except Exception:
                entry["body"] = body[:4000]
        report["isapi"][p] = entry
        mark = "OK " if st == 200 else "-- "
        print(f"  {mark}{p} -> {st}")

    for p in WEB_PAGES:
        st, body = fetch(base + p, args.user, args.password, auth_cache=auth)
        if st == 200 and body:
            opts = re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)<', body)
            report["web"][p] = {"status": st, "options": [{"value": v, "label": t.strip()} for v, t in opts][:200]}
            print(f"  OK {p} -> {st}, option-тегов: {len(opts)}")
        else:
            report["web"][p] = {"status": st}

    pa = report["isapi"].get("/ISAPI/System/Network/AdvancedPlatformAccess", {})
    if pa.get("json"):
        print("\n== Текущий платформенный доступ ==")
        print(json.dumps(pa["json"], ensure_ascii=False, indent=1)[:3000])

    caps = report["isapi"].get("/ISAPI/System/Network/AdvancedPlatformAccess/capabilities", {})
    if caps.get("json"):
        print("\n== Возможности платформенного доступа (доступные режимы) ==")
        print(json.dumps(caps["json"], ensure_ascii=False, indent=1)[:4000])

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print(f"\nОтчёт сохранён: {args.out}")
    print("Пришлите этот файл (или его содержимое) — по нему я точно скажу, есть ли в камере")
    print("режим Hik-Connect/海康互联 и какой адрес облака ей прописан.")


if __name__ == "__main__":
    import urllib.parse
    main()
