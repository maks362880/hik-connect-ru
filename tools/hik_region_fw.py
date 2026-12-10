#!/usr/bin/env python3
"""
hik_region_fw.py — сканер и патчер региона в файле прошивки Hikvision (.bin/.dig).

  --report            найти региональные маркеры (China/CN/_CN/ys7.com/Global/...) и показать их
  --replace OLD NEW   заменить ASCII-строку на строку ТОЙ ЖЕ ДЛИНЫ (с бэкапом)
  --replace-hex H1 H2 заменить байтовую последовательность той же длины (с бэкапом)

Примеры:
  python3 hik_region_fw.py --file firmware.bin --report
  python3 hik_region_fw.py --file firmware.bin --replace "V5.5.1_CN" "V5.5.1_EN"
  python3 hik_region_fw.py --file firmware.bin --replace-hex 434e5a00 455a5a00

Замены делайте на КОПИИ файла и только после бэкапа рабочей прошивки камеры.
"""
import argparse
import re
import shutil
import sys
from datetime import datetime

PRINTABLE = re.compile(rb"[\x20-\x7e]{4,}")
REGION_HINTS = re.compile(
    r"(China|Chinese|CHINA|MAINLAND|Mainland|ys7\.com|ezvizlife|_CN\b|\bCN_|"
    r"zh_CN|Chinese_|Global|GLOBAL|International|Russia|RUSSIAN|_RU\b|\bRU_|Region|REGION|"
    r"hik-connect|V5\.\d)", re.I)


def extract_strings(data, min_len=4):
    for m in PRINTABLE.finditer(data):
        s = m.group(0)
        if len(s) >= min_len:
            yield m.start(), s


def report(path, limit=200, ctx=0):
    data = open(path, "rb").read()
    print("Файл: " + path)
    print("Размер: " + str(len(data)) + " байт")
    hits = []
    for off, s in extract_strings(data):
        try:
            txt = s.decode("ascii")
        except Exception:
            continue
        if REGION_HINTS.search(txt):
            hits.append((off, txt))
    print("Найдено регионально-подобных строк: " + str(len(hits)))
    for off, txt in hits[:limit]:
        extra = ""
        if ctx:
            chunk = data[max(0, off - ctx): off + len(txt) + ctx]
            extra = "  |  " + "".join(chr(c) if 32 <= c < 127 else "." for c in chunk)
        print("  0x%08X  %s%s" % (off, txt[:110], extra))
    if len(hits) > limit:
        print("  ... ещё " + str(len(hits) - limit))
    return hits


def do_replace(path, old, new, hexmode=False):
    data = open(path, "rb").read()
    if hexmode:
        o = bytes.fromhex(old.replace(" ", ""))
        n = bytes.fromhex(new.replace(" ", ""))
    else:
        o = old.encode("utf-8")
        n = new.encode("utf-8")
    if len(o) != len(n):
        print("ОТКАЗ: длины различаются (%d != %d). Длина обязана совпадать, иначе "
              "смещения в образе сдвинутся и устройство не загрузится." % (len(o), len(n)))
        return 2
    count = data.count(o)
    if count == 0:
        print("Совпадений не найдено — ничего не изменено.")
        return 1
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = path + ".bak-" + stamp
    shutil.copy2(path, backup)
    print("Найдено совпадений: %d. Бэкап: %s" % (count, backup))
    open(path, "wb").write(data.replace(o, n))
    print("Записано: " + path)
    print("ВНИМАНИЕ: контрольная сумма образа может быть нарушена. "
          "Проверяйте загрузку на копии, держите оригинальную прошивку под рукой.")
    return 0


def main():
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--replace")
    ap.add_argument("--replace-hex", nargs=2, metavar=("OLDHEX", "NEWHEX"))
    ap.add_argument("--ctx", type=int, default=0)
    ap.add_argument("--limit", type=int, default=200)
    a = ap.parse_args()

    if a.replace_hex:
        return do_replace(a.file, a.replace_hex[0], a.replace_hex[1], hexmode=True)
    if a.replace:
        return do_replace(a.file, a.replace, a.replace)
    if a.report:
        report(a.file, limit=a.limit, ctx=a.ctx)
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
