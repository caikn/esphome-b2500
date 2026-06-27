#!/usr/bin/env bash
# Find the USB serial port of a connected ESP32 / ESP32-S3 dev board on macOS.
#
# Strategy: list /dev/cu.usbmodem* and /dev/cu.usbserial* / /dev/cu.SLAB*
# (CP210x). Prefer usbmodem (built-in USB-CDC, typical for ESP32-S3-N16R8)
# but fall back to the others. Prints the first match, or exits non-zero
# if nothing is found.
#
# Usage:
#   ./find-port.sh           # print one port
#   ./find-port.sh --all     # print all candidates, one per line
set -euo pipefail

shopt -s nullglob
all=(/dev/cu.usbmodem* /dev/cu.usbserial* /dev/cu.SLAB* /dev/cu.wchusbserial*)

if [[ ${#all[@]} -eq 0 ]]; then
  echo "ERROR: no candidate USB serial ports found in /dev/cu.usb*" >&2
  echo "  - check the cable (must be a data cable, not power-only)" >&2
  echo "  - try the OTHER USB-C port on the board (only one is wired to USB)" >&2
  echo "  - if the board is brand new, hold BOOT + tap RESET + release BOOT" >&2
  exit 1
fi

if [[ "${1:-}" == "--all" ]]; then
  printf '%s\n' "${all[@]}"
else
  printf '%s\n' "${all[0]}"
fi
