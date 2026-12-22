#!/bin/sh
# Meldet den RadarAuditor über das Claude-Abo an.
set -eu
cd "$(dirname "$0")"
DC="docker compose -f docker-compose.yml -f docker-compose.server.yml"
echo "Gleich erscheint ein Link. Oeffnen, bestaetigen, den angezeigten Code hier einfuegen."
stty cols 220 2>/dev/null || true
env -u ANTHROPIC_API_KEY /root/.local/bin/claude setup-token
echo
echo "Jetzt den langen Schluessel kopieren, der oben steht (beginnt mit sk-ant-oat)."
printf 'Hier einfuegen und Enter (bleibt unsichtbar): '
stty -echo; read -r T; stty echo; echo
case "$T" in sk-ant-oat*) ;; *) echo "Das war nicht der Schluessel. Nichts geaendert."; exit 1;; esac
[ "${#T}" -ge 90 ] || { echo "Der Schluessel ist unvollstaendig. Nichts geaendert."; exit 1; }
sed -i '/^CLAUDE_CODE_OAUTH_TOKEN=/d' .env
[ -z "$(tail -c1 .env)" ] || echo >> .env
printf 'CLAUDE_CODE_OAUTH_TOKEN=%s\n' "$T" >> .env
$DC up -d worker
$DC exec -T worker claude -p "Antworte nur mit OK." --model haiku && echo "FERTIG: Der RadarAuditor laeuft jetzt ueber dein Abo."
