#!/usr/bin/env bash
# Установка патченного Hik-Connect RU через adb.
set -euo pipefail
APK="${1:-Hik-Connect-RU-7.0.221-arm64.apk}"
PKG="com.connect.enduser"

command -v adb >/dev/null || { echo "adb не найден: поставьте platform-tools"; exit 1; }
adb get-state >/dev/null 2>&1 || { echo "Нет подключённого устройства (включите USB-отладку)"; exit 1; }

echo "==> Архитектура и место"
adb shell getprop ro.product.cpu.abi
adb shell df -h /data | tail -1

echo "==> Установка"
if adb install -r -d "$APK"; then
  echo "OK: установлено"
else
  echo "Не удалось поставить поверх официальной версии (разные подписи)."
  echo "Удалить официальное приложение? Данные официального приложения будут стёрты."
  read -r -p "Удалить com.connect.enduser? (y/N) " ans
  if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then
    adb uninstall "$PKG" || true
    adb install -r -d "$APK"
  else
    exit 3
  fi
fi

echo "==> Проверка"
adb shell pm list packages | grep "$PKG" || true
adb shell dumpsys package "$PKG" | grep -E 'versionName|versionCode' | head -2 || true
