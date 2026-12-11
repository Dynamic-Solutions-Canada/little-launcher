# Per-language capture hook for windows-build-tools' vm/app-test/capture-locales.sh (run in a fresh
# bash with set -Eeuo pipefail and the app_test_* helpers, with LOCALE and CAPTURE_OUT set,
# after the language switch, restart and 200% prepare).
# Every language shares one session, so capture.ps1 resets the app each time: it stops Little
# Launcher, writes seed-settings.json as its settings with this language's names from sample-data.json
# and the app's language set to LOCALE, and starts it again. This hook gives it the language, runs it
# in the desktop session and copies every raw capture the manifest names, with its .json sidecar, to
# "$CAPTURE_OUT/$LOCALE".
#
# Any failing command fails the language (the driver runs this with set -e on); the explicit checks
# below also make sure a language whose capture did not finish copies nothing.
here="$(dirname "${BASH_SOURCE[0]}")"

# The raw captures the manifest takes from one locale's folder, as base names without .png, once each
# (the hero and its screenshot can share a capture).
capture_names() {
    python3 -I - "$here/../manifest.json" <<'PY'
import json, os, sys
names = []
for entry in json.load(open(sys.argv[1], encoding="utf-8"))["microsoft"]:
    source = entry["source"]
    if "{locale}" in source:
        name = os.path.splitext(os.path.basename(source))[0]
        if name not in names:
            names.append(name)
print("\n".join(names))
PY
}

# Remove this language's staged captures, so a failed run never leaves an earlier run's files for the
# copy into raw/microsoft to pick up.
clear_staged() {
    rm -f "$CAPTURE_OUT/$LOCALE"/*-dark.png "$CAPTURE_OUT/$LOCALE"/*-dark.json
}
clear_staged

# capture.ps1 takes no arguments (app_test_ui), so its inputs go in a file beside it.
input="$(mktemp --suffix=.json)" || return 1
printf '{ "locale": "%s", "scale": 200 }\n' "$LOCALE" > "$input"
if ! app_test_put "$input" capture-input.json; then
    rm -f "$input"
    return 1
fi
rm -f "$input"

out="$(app_test_ui 'C:\apptest\capture.ps1' | tr -d '\r' || true)"
echo "$out"
if ! grep -q "^capture finished: $LOCALE\$" <<<"$out"; then
    echo "capture-locale.sh: $LOCALE did not finish; nothing copied" >&2
    return 1
fi

names="$(capture_names)" || return 1
for name in $names; do
    if ! app_test_get "out/$name.png" "$CAPTURE_OUT/$LOCALE/$name.png" ||
        ! app_test_get "out/$name.json" "$CAPTURE_OUT/$LOCALE/$name.json"; then
        echo "capture-locale.sh: $LOCALE: could not copy $name; nothing kept" >&2
        clear_staged
        return 1
    fi
done
echo "capture-locale.sh: $LOCALE: $(wc -w <<<"$names") captures in $CAPTURE_OUT/$LOCALE"
