#!/usr/bin/env sh
set -eu
project_root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
(cd "$project_root" && python3 -m pip install -e ".[ocr]")
if ! command -v tesseract >/dev/null 2>&1; then
  if command -v apt-get >/dev/null 2>&1; then
    sudo apt-get update
    sudo apt-get install -y tesseract-ocr
  elif command -v dnf >/dev/null 2>&1; then
    sudo dnf install -y tesseract
  elif command -v pacman >/dev/null 2>&1; then
    sudo pacman -Sy --noconfirm tesseract
  else
    printf 'Tesseract is not installed and no supported package manager was found\n' >&2
    exit 1
  fi
fi
bin_root="${HOME}/.local/bin"
launcher="${bin_root}/aicord"
mkdir -p "$bin_root"
cat > "$launcher" <<EOF
#!/usr/bin/env sh
export PYTHONPATH="${project_root}:\${PYTHONPATH:-}"
exec python3 -m aicord.cli "\$@"
EOF
chmod +x "$launcher"
case ":${PATH}:" in
  *":${bin_root}:"*) ;;
  *) printf '\nexport PATH="%s:\$PATH"\n' "$bin_root" >> "${HOME}/.profile" ;;
esac
printf 'Installed AICord launcher to %s\nRestart your shell, then run: aicord doctor\n' "$launcher"
