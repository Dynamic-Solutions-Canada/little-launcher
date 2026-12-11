# Once-per-session setup hook for windows-build-tools' vm/app-test/capture-locales.sh (sourced there,
# with the app_test_* helpers loaded, the shared guest scripts already in C:\apptest, the 200%
# screenshot desktop prepared and the clock pinned). Installs the Windows App Runtime and the newest
# dev package built from this repo (.artifacts/windows-build, or CAPTURE_MSIX), then copies capture.ps1
# and its fixtures (seed-settings.json, sample-data.json) into the guest for capture-locale.sh.
here="$(dirname "${BASH_SOURCE[0]}")"
msix="${CAPTURE_MSIX:-}"
if [[ -z "$msix" ]]; then
    # A dev build writes an -x64.msix or an -x64.msixbundle; take the newest of either.
    msix="$(ls -t .artifacts/windows-build/*/artifacts/*-x64.msix .artifacts/windows-build/*/artifacts/*-x64.msixbundle 2>/dev/null | head -1 || true)"
fi
if [[ ! -f "$msix" ]]; then
    log "no dev package; build one with npm run package:desktop:dev, or set CAPTURE_MSIX"
    return 1
fi
log "package $(basename "$msix")"

app_test_put_runtime
# Keep the file's extension (.msix or .msixbundle) in the guest.
package="app.${msix##*.}"
app_test_put "$msix" "$package"
app_test_run "& C:\\apptest\\install-package.ps1 -Msix C:\\apptest\\$package" | tr -d '\r' | tail -2

for file in "$here/capture.ps1" "$here"/*.json; do
    app_test_put "$file"
done
