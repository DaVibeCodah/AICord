#!/usr/bin/env sh
set -eu
project_root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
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
