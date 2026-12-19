#!/usr/bin/env bash
# Kamerachi — Linux/macOS'da bitta buyruq bilan o'rnatish va ishga tushirish.
#   ./setup.sh          o'rnatish + boshqaruv paneli (http://localhost:8070)
#   ./setup.sh demo     o'rnatish + demo panel (http://localhost:8071, parol demo1234)
#   ./setup.sh install  faqat o'rnatish
#   ./setup.sh service  o'rnatish + avtomatik ishga tushish (kompyuter yoqilganda kuzatuv va panel o'zi ishlaydi)
# Versiyalar mahkamlangan: Python (.python-version), kutubxonalar (uv.lock),
# modellar (models/SHA256SUMS) — har kompyuterda aynan bir xil narsa o'rnatiladi.
set -euo pipefail
cd "$(dirname "$0")"

step() { printf '\n\033[1;34m== %s\033[0m\n' "$1"; }

step "1/4 uv"
if ! command -v uv >/dev/null 2>&1; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
fi

step "2/4 Python $(cat .python-version) va kutubxonalar (uv.lock bo'yicha)"
uv sync --frozen --python-preference only-managed

step "3/4 Modellar"
uv run kamerachi download-model
if command -v sha256sum >/dev/null 2>&1; then
    (cd models && sha256sum --quiet -c SHA256SUMS)
else
    (cd models && shasum -a 256 --quiet -c SHA256SUMS)
fi
echo "Modellar tekshirildi (SHA256 mos)."

step "4/4 Sozlash fayllari"
if [ ! -f .env ]; then
    cp .env.example .env
    chmod 600 .env
    echo ".env yaratildi — kamera paroli va Telegram tokenini shu yerga yozing."
fi

install_service() {
    local root unit_dir py
    root="$(pwd)"
    py="$root/.venv/bin/python"
    unit_dir="$HOME/.config/systemd/user"
    mkdir -p "$unit_dir" data
    cat > "$unit_dir/kamerachi.service" <<UNIT
[Unit]
Description=Kamerachi kuzatuv xizmati
After=network-online.target
# config.yaml panelda yaratiladi — undan oldin xizmat ishga tushmaydi.
ConditionPathExists=$root/config.yaml

[Service]
WorkingDirectory=$root
ExecStart=$py -m kamerachi.cli --config $root/config.yaml --log-file $root/data/kamerachi.log run
Restart=always
RestartSec=10

[Install]
WantedBy=default.target
UNIT
    cat > "$unit_dir/kamerachi-panel.service" <<UNIT
[Unit]
Description=Kamerachi boshqaruv paneli (http://localhost:8070)

[Service]
WorkingDirectory=$root
ExecStart=$py -m kamerachi.cli --config $root/config.yaml panel --port 8070
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
UNIT
    systemctl --user daemon-reload
    systemctl --user enable kamerachi.service
    systemctl --user enable --now kamerachi-panel.service
    [ -f config.yaml ] && systemctl --user restart kamerachi.service
    # Foydalanuvchi tizimga kirmasa ham (kompyuter yoqilishi bilan) xizmatlar ishlashi uchun.
    if ! loginctl enable-linger "$USER" 2>/dev/null; then
        echo "Diqqat: quyidagini bir marta bajaring (parol so'raydi):  sudo loginctl enable-linger $USER"
    fi
    echo "Tayyor. Panel: http://localhost:8070 — kompyuter qayta yoqilganda ham o'zi ishlaydi."
    echo "Holat: systemctl --user status kamerachi   Log: journalctl --user -u kamerachi -f"
}

case "${1:-panel}" in
    service) install_service ;;
    install) echo "Tayyor. Ishga tushirish: uv run kamerachi panel --open" ;;
    demo)    exec uv run kamerachi demo --port 8071 ;;
    panel)   exec uv run kamerachi panel --port 8070 --open ;;
    *)       echo "Noma'lum buyruq: $1 (panel | demo | install | service)"; exit 2 ;;
esac
