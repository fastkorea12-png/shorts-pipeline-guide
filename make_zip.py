"""starter/ + 지침 → shorts-starter.zip (한글 이름은 UTF-8로 저장)"""
import subprocess, zipfile
from pathlib import Path
R = Path(__file__).resolve().parent
files = subprocess.run(["git", "-c", "core.quotepath=off", "ls-files", "-co", "--exclude-standard", "starter"], cwd=R, capture_output=True, text=True, check=True).stdout.split("\n")
with zipfile.ZipFile(R / "shorts-starter.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for d in ("input", "music", "shorts"):
        z.writestr(d + "/", "")
    z.write(R / "쇼츠_편집_지침.md", "쇼츠_편집_지침.md")
    for f in sorted(filter(None, files)):
        z.write(R / f, f.removeprefix("starter/"))
    print(*z.namelist(), sep="\n")
