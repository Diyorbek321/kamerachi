#!/usr/bin/env bash
# O'z kompyuteringizda sinash. Veb-kamera = "sinov xonasi", hozirdan boshlab N daqiqalik "dars".
#
#   ./demo/run_demo.sh            # veb-kamera, 10 daqiqa
#   MINUTES=5 ./demo/run_demo.sh  # 5 daqiqa
#   ./demo/run_demo.sh video.mp4  # veb-kamera o'rniga video fayl
#   ./demo/run_demo.sh "rtsp://admin:PAROL@192.168.1.64:554/Streaming/Channels/102"
#
# Dars zonasi — butun kadr (noutbuk oldida o'tirish uchun qulay). Kim "o'qituvchi"
# ekanini YUZ hal qiladi: siz o'tirsangiz — "bor", boshqa odam o'tirsa — "tanilmadi",
# hech kim bo'lmasa — "yo'q". Aniq ishlashi uchun: yuz to'liq kadrda, yorug'lik OLDINGIZDA.
# Ctrl+C yoki vaqt tugashi bilan hisobot chiqadi.
#
# Jonli monitor: brauzerda http://127.0.0.1:8090 — video ustida ism, skelet, TIK TURIBDI / O'TIRIBDI.
# Tik turishni sinash: kameradan 2–3 m uzoqlashing, tizzalaringiz kadrda bo'lsin.
#
# Yuz tanish: birinchi ishga tushirishda yuzingiz ro'yxatdan o'tkaziladi
# (TEACHER ismi bilan). Keyin faqat SIZ "o'qituvchi" hisoblanasiz —
# zonaga boshqa odam o'tirsa, hisobotda "yuzi tanilmadi" chiqadi.
#   TEACHER="Diyorbek" ./demo/run_demo.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$ROOT/demo/run"
K="$ROOT/.venv/bin/kamerachi"
CAMERA="${1:-0}"
MINUTES="${MINUTES:-10}"
PORT="${PORT:-8765}"
TEACHER="${TEACHER:-Diyorbek}"
BADGE="${BADGE:-yellow}"   # bedjik rangi: yellow orange green blue pink red
TZ_NAME="Asia/Tashkent"

mkdir -p "$WORK"
[ -x "$K" ] || (cd "$ROOT" && uv sync -q)

export AGENT_TOKEN_DEMO="demo-$(head -c 16 /dev/urandom | od -An -tx1 | tr -d ' \n')"
export DASHBOARD_TOKEN_DEMO="dash-$(head -c 12 /dev/urandom | od -An -tx1 | tr -d ' \n')"
START=$(TZ=$TZ_NAME date +%H:%M)
END=$(TZ=$TZ_NAME date -d "+$((MINUTES + 1)) min" +%H:%M)
if [[ "$END" < "$START" ]]; then
  echo "Dars yarim tundan o'tib ketadi — ertaga yoki MINUTES ni kamaytirib sinang." >&2
  exit 1
fi

cat > "$WORK/config.yaml" <<EOF
timezone: $TZ_NAME
database: data/demo.db
schedule_file: schedule.csv
sample_interval_sec: 1
detector:
  model_path: $ROOT/models/yolox_s.onnx
  threads: 4
faces:
  enabled: true
  detector_model: $ROOT/models/face_detection_yunet_2023mar.onnx
  recognizer_model: $ROOT/models/face_recognition_sface_2021dec.onnx
  identity_window_min: 2    # sinovda: yuz 2 daqiqa ichida bir marta ko'rinsa yetadi
posture:
  enabled: true
  model_path: $ROOT/models/rtmpose-s.onnx
badge:
  enabled: true
  color: $BADGE
live:
  enabled: true
  host: 127.0.0.1
  port: ${LIVE_PORT:-8090}
dashboard:
  enabled: true
  token: \${DASHBOARD_TOKEN_DEMO}
server:
  host: 127.0.0.1
  port: $PORT
analysis:
  absence_alert_min: 2      # sinovda tezroq ko'rinsin
  badge_min_samples: 5
  late_alert_min: 1
  early_alert_min: 1
telegram:
  bot_token: \${TELEGRAM_BOT_TOKEN:-}
  chat_id: \${TELEGRAM_CHAT_ID:-}
rooms:
  - id: room-demo
    name: "Sinov xonasi"
    camera_url: "$CAMERA"
    teacher_zone: [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]
    agent_token: \${AGENT_TOKEN_DEMO}
EOF
# Telegram sozlanmagan bo'lsa, bo'limni olib tashlaymiz.
if [ -z "${TELEGRAM_BOT_TOKEN:-}" ]; then
  sed -i '/^telegram:/,/^  chat_id:/d' "$WORK/config.yaml"
fi

printf "room_id,weekday,start,end,teacher,group\nroom-demo,%s,%s,%s,%s,Demo\n" \
  "$(TZ=$TZ_NAME date +%u)" "$START" "$END" "$TEACHER" > "$WORK/schedule.csv"

cd "$WORK"
for m in yolox_s.onnx face_detection_yunet_2023mar.onnx face_recognition_sface_2021dec.onnx rtmpose-s.onnx; do
  [ -f "$ROOT/models/$m" ] || { "$K" --config config.yaml download-model; break; }
done

if ! "$K" --config config.yaml teachers 2>&1 | grep -q -- "$TEACHER —"; then
  echo "== 0/3 Yuzni ro'yxatdan o'tkazish: $TEACHER =="
  echo "   Kameraga yolg'iz qarang, boshingizni sekin chapga-o'ngga buring (~10 soniya)"
  "$K" --config config.yaml enroll --name "$TEACHER" --camera "$CAMERA"
fi

echo "== 1/3 Kamera tekshiruvi =="
"$K" --config config.yaml check-camera --room room-demo
echo "   Surat: $WORK/data/snapshots/room-demo.jpg — yuzingiz to'liq ko'rinyaptimi, tekshiring"

PIDS=()
cleanup() {
  trap - INT TERM EXIT
  [ -n "${STTY_SAVED:-}" ] && stty "$STTY_SAVED"
  echo; echo "== To'xtatilmoqda =="
  for pid in "${PIDS[@]}"; do kill "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
  echo; echo "== 3/3 HISOBOT =="
  if [ -n "${TELEGRAM_BOT_TOKEN:-}" ]; then
    "$K" --config config.yaml report --send
  else
    "$K" --config config.yaml report
  fi
  echo; "$K" --config config.yaml rating --days 7
}
trap cleanup INT TERM EXIT
# Ctrl+Z (pauza) jarayonlarni muzlatib, kamerani band qilib qo'yadi — sinov paytida o'chiriladi.
if [ -t 0 ]; then
  STTY_SAVED=$(stty -g)
  stty susp undef
fi

echo "== 2/3 Ishga tushdi: $START dan $MINUTES daqiqa. Kameraga qarab o'tiring (yuz to'liq kadrda), keyin ketib ko'ring yoki boshqa odamni o'tqazing. To'xtatish: Ctrl+C (Ctrl+Z o'chirilgan) =="
"$K" --config config.yaml server > server.log 2>&1 &
PIDS+=($!)
# Process substitution: $! — worker'ning o'zi (pipe'dagi grep emas), shunda to'xtatish aniq ishlaydi.
"$K" --config config.yaml -v worker > >(grep --line-buffered -E "odamlar|yuzlar|yuz tanish|Jonli|ONLAYN|OFLAYN|ulan|xato") 2>&1 &
PIDS+=($!)

# Jonli monitorni brauzerda ochish (grafik muhit bo'lsa).
LIVE_URL="http://127.0.0.1:${LIVE_PORT:-8090}/"
echo "== JONLI MONITOR: $LIVE_URL =="
echo "== DASHBOARD:      http://127.0.0.1:$PORT/dashboard  (token: $DASHBOARD_TOKEN_DEMO) =="
echo "   Bedjik sinovi: ko'kragingizga $BADGE rangli qog'oz/lenta yopishtiring (kaft kattaligida)"
if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && command -v xdg-open >/dev/null && [ -z "${NO_BROWSER:-}" ]; then
  (sleep 4; xdg-open "$LIVE_URL" >/dev/null 2>&1) &
fi

# SIMULYATSIYA: haqiqiy agent faqat Windows'da ishlaydi. Bu yerda birinchi yarim
# vaqt "PowerPoint ochiq", qolgan vaqt "Telegram ochiq" deb yuboriladi.
sleep 3
DEADLINE=$(( $(date +%s) + MINUTES * 60 ))
HALF=$(( $(date +%s) + MINUTES * 30 ))
while [ "$(date +%s)" -lt "$DEADLINE" ]; do
  if [ "$(date +%s)" -lt "$HALF" ]; then
    BODY='{"room_id":"room-demo","process":"POWERPNT.EXE","title":"Dars 5.pptx - PowerPoint"}'
  else
    BODY='{"room_id":"room-demo","process":"Telegram.exe","title":"Telegram"}'
  fi
  curl -s -o /dev/null -X POST "http://127.0.0.1:$PORT/api/agent/heartbeat" \
    -H 'Content-Type: application/json' -H "X-Agent-Token: $AGENT_TOKEN_DEMO" -d "$BODY" || true
  sleep 15
done
