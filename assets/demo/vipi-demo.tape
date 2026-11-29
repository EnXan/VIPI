# Records assets/demo/vipi-demo.gif with VHS (https://github.com/charmbracelet/vhs).
# Run from the repository root after
# `vipi setup --ocr-mode speed --detector wolf-defender`:
#   vhs assets/demo/vipi-demo.tape
# The scan is real and recorded in real time; re-record whenever the CLI
# output changes.

Output assets/demo/vipi-demo.gif

Require vipi

Set Shell zsh
Set FontSize 18
Set Width 1200
Set Height 640
Set Padding 24
Set TypingSpeed 40ms

# Use the project environment if there is one (VHS starts a fresh shell, so an
# activated venv is not inherited) and hide third-party model-loading progress bars.
Hide
Type "[ -f .venv/bin/activate ] && source .venv/bin/activate"
Enter
Type "export HF_HUB_DISABLE_PROGRESS_BARS=1 TRANSFORMERS_VERBOSITY=error"
Enter
# Scan a copy in a short folder so the recording shows no personal paths.
Type "mkdir -p /tmp/vipi-demo && cp examples/*.png /tmp/vipi-demo/ && cd /tmp/vipi-demo"
Enter
Type "PROMPT='$ '"
Enter
# Warm up: one unrecorded scan loads the models once, so the recorded scan
# reads them from a warm file cache, as on a machine that scans regularly.
Type "vipi scan clean.png --ocr-mode speed --detector wolf-defender >/dev/null 2>&1; echo WARM''ED"
Enter
Wait+Screen@300s /WARMED/
Type "clear"
Enter
Show

Type "vipi scan hidden-injection.png --ocr-mode speed --detector wolf-defender --verbose"
Sleep 500ms
Enter

# A warm local speed scan with Wolf Defender takes about 6 s on Apple Silicon.
Wait+Screen@120s /images completed/
Sleep 4s
