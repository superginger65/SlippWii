"""Makes the rollback beta's zip: the app alone, to sit beside an installed SlippWii.

    python tools/make_beta.py 1.4.0-beta.3
    python tools/make_beta.py --teams 1.10.0-teams.1

The zip adds one folder to the SD card, apps/SlippWii-Rollback ("SlippWii Rollback (beta)" in the
Homebrew Channel). It uses the slippwii folder that SlippWii 1.3 installed, so nothing of Slippi's
is in it.

What is built, and how a beta differs from the tree as committed:

  - the kernel's compiled-in settings (Nintendont/kernel/slippi_online/so_test_config.inc) are
    "rollback=1" and nothing else: no log host, no test setting;
  - the online boot codes (Nintendont/kernel/gecko/g_online_boot.bin) are built with --rollback:
    the engine a player has (tools/build_online_boot.py);
  - tools/build.sh makes the loader with the kernel in it.

The repo's files are put back afterwards, the release's boot.dol among them (dist/sd/apps/SlippWii).
Writes build/release-beta/SlippWii-Rollback-vVERSION.zip and build/release-beta/pkg/ (the same,
unzipped). The tree must be clean (or --allow-dirty), and SLIPPWII_VERSION
(Nintendont/common/include/Metadata.h) must be VERSION: it is what the loader's screen and a log
on the card say.

--teams: Teams with rollback (docs/FOUR_PLAYERS.md), to play with people on Slippi's servers, as
apps/SlippWii-Teams. Its settings are TEAMS_SETTINGS and its codes have TEAMS_CODES, nothing
else of the tests. Settings compiled in make it a test build to the kernel, so Ranked is refused:
that is wanted. The version is written into Metadata.h for the build alone.
"""
import argparse
import datetime
import hashlib
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NIN = ROOT / 'Nintendont'
INC = NIN / 'kernel/slippi_online/so_test_config.inc'
VERSION_H = NIN / 'common/include/Metadata.h'
BOOT = NIN / 'kernel/gecko/g_online_boot.bin'
EXTRA = NIN / 'kernel/gecko/g_online_extra.bin'
DOL = NIN / 'loader/loader.dol'
DIST = ROOT / 'dist/sd/apps/SlippWii/boot.dol'
OUT = ROOT / 'build/release-beta'
APP = 'apps/SlippWii-Rollback'

TEAMS_APP = 'apps/SlippWii-Teams'
# (multi_stream=0: no replay stream to a mirroring PC while a game with several opponents runs: with it 650 late frames in 40 s)
TEAMS_SETTINGS = 'test_multi_rollback=3\\ntest_multi_direct=1\\nmulti_stream=0\\n'
# (--late-at: a log from the card says when pictures came late)
TEAMS_CODES = ['--fast-anim', '--fast-trig', '--mem1-reserve=4', '--late-at']
TEAMS_META = (('SlippWii Rollback (beta)', 'SlippWii Teams (test)'),
              ('Slippi Online with rollback netcode (beta)', 'Teams with rollback (test)'),
              ('Beta: Slippi Online with rollback netcode, from a real Wii against PC players (Direct and Unranked). '
               'Needs SlippWii 1.3.0 or later installed',
               'Test version: Slippi Online with rollback in Teams too. Ranked is off in it: play Ranked with SlippWii itself. '
               'Needs SlippWii 1.9.1 or later installed'))

META = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<app version="1">
	<name>SlippWii Rollback (beta)</name>
	<coder>2gifts (Slippi Nintendont: FIX94, crediar, Fizzi, et al.)</coder>
	<version>{version}</version>
	<release_date>{date}</release_date>
	<short_description>Slippi Online with rollback netcode (beta)</short_description>
	<long_description>Beta: Slippi Online with rollback netcode, from a real Wii against PC players (Direct and Unranked). Needs SlippWii 1.3.0 or later installed: it uses the same slippwii folder. Needs a wired USB LAN adapter.

Unofficial and open source (GPLv2). Not affiliated with or endorsed by Project Slippi or Nintendo. Based on Slippi Nintendont.

https://github.com/2gifts/SlippWii</long_description>
	<no_ios_reload/>
	<ahb_access/>
</app>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('version', help='e.g. 1.4.0-beta.3')
    ap.add_argument('--allow-dirty', action='store_true', help='build with uncommitted changes in the tree')
    ap.add_argument('--teams', action='store_true', help='Teams with rollback, as apps/SlippWii-Teams')
    args = ap.parse_args()
    app = TEAMS_APP if args.teams else APP
    v = args.version
    kind = 'teams' if args.teams else 'beta'
    if not re.fullmatch(rf'\d+\.\d+\.\d+-{kind}\.\d+', v):
        sys.exit(f'the version: X.Y.Z-{kind}.N')
    dirty = subprocess.run(['git', 'status', '--porcelain'], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    if dirty and not args.allow_dirty:
        sys.exit(f'the tree is not clean (--allow-dirty to build anyway):\n{dirty}')
    meta_h = VERSION_H.read_text(encoding='utf-8', errors='replace')
    have = re.search(r'#define SLIPPWII_VERSION\s+"([^"]*)"', meta_h).group(1)
    if have != v and not args.teams:
        sys.exit(f'SLIPPWII_VERSION is "{have}" (Nintendont/common/include/Metadata.h): it must be "{v}"')

    saved = {p: p.read_bytes() for p in (INC, BOOT, EXTRA, DOL, DIST, VERSION_H) if p.exists()}
    try:
        if args.teams:
            INC.write_text(f'/* Teams with rollback (tools/make_beta.py) */\n"{TEAMS_SETTINGS}"\n')
            VERSION_H.write_bytes(saved[VERSION_H].replace(f'"{have}"'.encode(), f'"{v}"'.encode()))
        else:
            INC.write_text('/* The rollback beta: rollback on, and nothing else (tools/make_beta.py) */\n"rollback=1\\n"\n')
        subprocess.run([sys.executable, str(ROOT / 'tools/build_online_boot.py'), '--rollback',
                        *(TEAMS_CODES if args.teams else [])], check=True, cwd=ROOT)
        codes = BOOT.read_bytes()
        r = subprocess.run(['sh', 'tools/build.sh'], capture_output=True, text=True, cwd=ROOT)
        if r.returncode:
            sys.exit(f'build failed:\n{r.stdout[-3000:]}{r.stderr[-3000:]}')
        dol = DOL.read_bytes()
    finally:
        for p, b in saved.items():
            p.write_bytes(b)

    pkg = OUT / 'pkg' / app
    if (OUT / 'pkg').exists():
        shutil.rmtree(OUT / 'pkg')
    pkg.mkdir(parents=True)
    meta = META.format(version=v, date=f'{datetime.date.today():%Y%m%d}')
    for a, b in TEAMS_META if args.teams else ():
        if a not in meta:
            sys.exit(f'TEAMS_META: not in the text: {a}')
        meta = meta.replace(a, b)
    icon = (ROOT / 'release/apps/SlippWii/icon.png').read_bytes()
    (pkg / 'boot.dol').write_bytes(dol)
    (pkg / 'meta.xml').write_text(meta, encoding='utf-8', newline='\n')
    (pkg / 'icon.png').write_bytes(icon)
    out = OUT / f'{app[5:]}-v{v}.zip'
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(f'{app}/boot.dol', dol)
        z.writestr(f'{app}/icon.png', icon)
        z.writestr(f'{app}/meta.xml', meta)
    head = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    print(f'{out} ({out.stat().st_size // 1024} KB), from {head}{" with uncommitted changes" if dirty else ""}\n'
          f'  zip sha256 {hashlib.sha256(out.read_bytes()).hexdigest()}\n'
          f'  boot.dol sha256 {hashlib.sha256(dol).hexdigest()} ({len(dol)} bytes)\n'
          f'  online boot codes {len(codes)} bytes; the repo\'s files are as they were')


if __name__ == '__main__':
    main()
