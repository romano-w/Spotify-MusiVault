# Build from the project root: pyinstaller --noconfirm packaging/musivault.spec
from pathlib import Path

root = Path(SPECPATH).parent
icon = str(root / "scripts" / "musivault.ico")
analysis = Analysis(
    [str(root / "packaging" / "launcher.py")],
    pathex=[str(root)],
    datas=[(str(root / "frontend" / "dist"), "frontend/dist")],
)
archive = PYZ(analysis.pure)


def program(name, console):
    return EXE(
        archive,
        analysis.scripts,
        exclude_binaries=True,
        name=name,
        console=console,
        icon=icon,
    )


COLLECT(
    program("MusiVault", True),
    program("MusiVaultSync", False),
    analysis.binaries,
    analysis.datas,
    name="MusiVault",
)
