"""Build a standalone, dependency-free Python archive from a source checkout."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = b"from waitprobe.cli import main\nraise SystemExit(main())\n"


def build(target: Path) -> None:
    package = ROOT / "waitprobe"
    files = [ROOT / "LICENSE", package / "report.html", *sorted(package.glob("*.py"))]
    target.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(target, "w") as archive:
        # Fixed member timestamps and relative names keep local paths out of the archive.
        archive.writestr(ZipInfo("__main__.py"), LAUNCHER)
        for file in files:
            name = file.relative_to(ROOT).as_posix()
            archive.writestr(ZipInfo(name), file.read_bytes(), compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    build(ROOT / "dist" / "waitprobe.pyz")
