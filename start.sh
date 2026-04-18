#!/bin/sh
set -e
exec uvicorn gitsignal.main:app --host 0.0.0.0 --port "${PORT:-8896}"
