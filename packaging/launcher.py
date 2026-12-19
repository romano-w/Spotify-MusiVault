"""Entry point for the installed Windows app.

MusiVault.exe opens the dashboard; MusiVaultSync.exe (no window) is the daily backup.
"""

import ctypes
import sys
from pathlib import Path

from spotify_musivault.cli import run


def main():
    arguments = sys.argv[1:]
    if not arguments:
        nightly = Path(sys.executable).stem.lower() == "musivaultsync"
        arguments = ["sync"] if nightly else ["serve"]
    if arguments != ["serve"]:
        return run(arguments)
    ctypes.windll.kernel32.SetConsoleTitleW("MusiVault - close this window to stop")
    try:
        code = run(arguments)
    except Exception as exc:  # The window is minimized, so a traceback there would go unseen.
        code, reason = 1, str(exc)
    else:
        reason = "See the MusiVault window for details."
    if code:
        ctypes.windll.user32.MessageBoxW(
            None, f"MusiVault could not start.\n\n{reason}", "MusiVault", 0x10
        )
    return code


if __name__ == "__main__":
    raise SystemExit(main())
