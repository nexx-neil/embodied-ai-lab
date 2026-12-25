"""Assemble a private, offline G1 bundle on Linux. No robot or DDS access."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parent
NAME = "g1-pc2-deploy-v1"
MODEL = "e24_0355000_lean35kfs.tar.gz"
MODEL_URL = "https://github.com/NJU-R-L-Group-Embodied-Lab/SuperMimic-Repro-Sim2Real/releases/download/v1.1/" + MODEL
MODEL_HASH = "16a85ae9df669e2516c721050d2fa5fe2fa67627ac5b2edc76a3271732afaf9d"
REPOS = {
    "unitree_sdk2": "b7fec6020eb93d4c059a6edf19905e12a75a8d3d",
    "vendor/unitree_sdk2_python": "814556d15970dd2ecf1c9984e845ca02ab07e206",
    "unitree_mujoco": "1eb6642e3f3fdfb7fb13a9794fd6a2dd93ea0e7d",
    "cyclonedds": "2cdd114cbd18340c606573b4cc8dc20cc161ec5a",
}


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as fp:
        for chunk in iter(lambda: fp.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(path, expected):
    if digest(path) != expected:
        raise SystemExit(f"SHA-256 mismatch: {path}")


def manifest(filename):
    data = {}
    for line in (ROOT / filename).read_text().splitlines():
        checksum, name = line.split("  ./", 1)
        if Path(name).is_absolute() or ".." in Path(name).parts or name in data:
            raise ValueError(name)
        data[name] = checksum
    return data


def download(cache, url, expected, offline):
    path = cache / url.rsplit("/", 1)[1]
    if not path.exists():
        if offline:
            raise SystemExit(f"Missing cached file: {path}")
        part = path.with_name(path.name + ".part")
        subprocess.run(["curl", "-fLsS", "--proto", "=https", "--retry", "3",
                        "--connect-timeout", "20", "-o", part, url], check=True)
        verify(part, expected)
        part.replace(path)
    verify(path, expected)
    return path


def checkout(cache, prefix, revision, offline):
    name = Path(prefix).name
    repo = cache / name
    if not (repo / ".git").is_dir():
        if offline or repo.exists():
            raise SystemExit(f"Missing Git checkout: {repo}")
        subprocess.run(["git", "init", "-q", repo], check=True)
    git = ["git", "-C", repo]
    if subprocess.run(git + ["cat-file", "-e", revision], stderr=subprocess.DEVNULL).returncode:
        if offline:
            raise SystemExit(f"Missing commit in {repo}: {revision}")
        owner = "eclipse-cyclonedds" if name == "cyclonedds" else "unitreerobotics"
        subprocess.run(git + ["fetch", "--depth=1", f"https://github.com/{owner}/{name}.git",
                              revision], check=True)
    return git


def unpack_selected(archive, root, wanted):
    with tarfile.open(archive) as tar:
        for member in tar:
            name = member.name.removeprefix("./")
            if name in wanted and member.isfile():
                dest = root / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(member) as src, dest.open("xb") as target:
                    shutil.copyfileobj(src, target)


def assemble(cache, root, assets, offline):
    model = download(cache, MODEL_URL, MODEL_HASH, offline)
    unpack_selected(model, root, {n for n in assets if n.startswith("deploy_artifacts/")})
    links = json.loads((ROOT / "pypi.json").read_text())
    for name, sha in assets.items():
        if not name.startswith("deps/") or name.endswith("cyclonedds-0.10.5.tar.gz"):
            continue
        base = Path(name).name
        url = ("https://ports.ubuntu.com/ubuntu-ports/pool/main/t/tmux/" + base
               if base.endswith(".deb") else links[base])
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(download(cache, url, sha, offline), target)

    for prefix, revision in REPOS.items():
        print("Preparing", prefix, flush=True)
        git = checkout(cache, prefix, revision, offline)
        if prefix == "cyclonedds":
            out = root / "deps/cyclonedds-0.10.5.tar.gz"
            subprocess.run(git + ["archive", "--format=tar.gz", "--prefix=cyclonedds/",
                                  "-o", out, revision], check=True)
            continue
        archive = root.parent / "source.tar"
        subprocess.run(git + ["archive", "--format=tar", "--prefix=" + prefix + "/",
                              "-o", archive, revision], check=True)
        unpack_selected(archive, root, {n for n in assets if n.startswith(prefix + "/")})
        archive.unlink()
    for path in root.glob("unitree_sdk2/thirdparty/lib/*/libdds*.so"):
        alias = path.with_name(path.name + ".0")
        if not alias.exists() and str(alias.relative_to(root)) in assets:
            alias.symlink_to(path.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / ".cache")
    parser.add_argument("--offline", action="store_true", help="Require pre-populated cache")
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    cache, out = args.cache.resolve(), args.out.resolve()
    cache.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    archive = out / (NAME + ".tar.gz")
    check = out / (archive.name + ".sha256")
    if archive.exists() or check.exists():
        parser.error("Use a fresh --out directory to preserve your existing bundle.")
    sources, assets = manifest("sources.sha256"), manifest("assets.sha256")
    with tempfile.TemporaryDirectory(dir=out) as work:
        root = Path(work) / NAME
        for name, sha in sources.items():
            verify(ROOT / name, sha)
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, root / name)
        assemble(cache, root, assets, args.offline)
        with (root / "MANIFEST.sha256").open("w") as fp:
            for name, sha in sorted({**sources, **assets}.items()):
                verify(root / name, sha)
                print(f"{sha}  ./{name}", file=fp)
        tmp = Path(work) / archive.name
        subprocess.run(["tar", "-czf", tmp, "-C", work, NAME], check=True)
        tmp.rename(archive)
    check.write_text(f"{digest(archive)}  {archive.name}\n")
    print(f"Verified {len(assets)} external files. Bundle: {archive}")


if __name__ == "__main__":
    main()
