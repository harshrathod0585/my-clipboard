# My Clipboard

Lightweight macOS menu-bar clipboard manager. Polls the system pasteboard, keeps recent history (deduped, most-recent-first), and shows a searchable popover from the menu bar icon.

## Features
- Menu bar icon (paperclip), no dock icon
- Auto-captures text copied to clipboard (polled every 0.5s)
- Searchable, paginated history (10 items/page)
- Click an item to copy it back to clipboard
- History persisted to `~/.clipboard_manager.json` (last 500 items)

## Requirements
- macOS
- Python 3 with [pyobjc](https://pypi.org/project/pyobjc/) (`pip install pyobjc`)

## Install

```bash
git clone https://github.com/harshrathod0585/my-clipboard.git
cd my-clipboard
./install.sh
```

This builds `My Clipboard.app` into `/Applications`, wired to your `python3`. Launch with:

```bash
open '/Applications/My Clipboard.app'
```

To start automatically at login, add it in **System Settings → General → Login Items**.

## Uninstall

```bash
rm -rf '/Applications/My Clipboard.app'
rm ~/.clipboard_manager.json
```

## Notes
- Logs go to `/tmp/my_clipboard.log`.
- On first launch, macOS may ask for Accessibility/Automation permissions for clipboard/pasteboard access.
