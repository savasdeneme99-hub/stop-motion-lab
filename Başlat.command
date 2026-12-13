#!/bin/zsh
cd "${0:A:h}" || exit 1
export PATH="/opt/homebrew/bin:$HOME/.npm-global/bin:$HOME/.local/bin:$PATH"
[[ -x .venv/bin/python ]] || { echo 'Önce Terminal içinde bash setup.sh çalıştırın.'; exit 1; }
exec .venv/bin/python studio.py --open
