"""Check the installer's staging contract without printing container secrets."""
import json
import os
from pathlib import Path
import sys


def configured_library():
    # The setup wizard may already have run on a different volume.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from musik import paths

    if not paths._config_data().get("directory"):
        sys.exit("config.yaml: directory fehlt")
    root = paths.library_root()
    incoming = os.path.join(root, "_incoming")
    real = os.path.realpath
    if real(paths.incoming_path()) != real(incoming):
        sys.exit("musik.incoming_dir stimmt nicht mit <library>/_incoming überein")
    roots = (paths.musik_config().get("ingest") or {}).get("roots")
    if isinstance(roots, str):
        roots = [roots]
    allowed = {real(incoming), real(os.path.join(incoming, "musicgrabber"))}
    if roots and not any(real(str(r).strip()) in allowed for r in roots):
        sys.exit("musik.ingest.roots enthält das MusicGrabber-Staging nicht")
    print(root)


def mount(mode, uid, gid):
    data = json.load(sys.stdin)
    if mode == "compose":
        service = data["services"]["musicgrabber"]
        env = service["environment"]
        volume, = (v for v in service["volumes"] if v["target"] == "/music")
        if (volume["type"] != "bind" or volume.get("read_only")
                or volume.get("bind", {}).get("create_host_path")):
            sys.exit("Compose: /music braucht einen beschreibbaren Bind-Mount ohne Auto-Anlage")
        source = volume["source"]
    else:
        container, = data
        if not container["State"]["Running"]:
            sys.exit("MusicGrabber läuft nicht")
        env = dict(pair.split("=", 1) for pair in container["Config"]["Env"])
        volume, = (v for v in container["Mounts"] if v["Destination"] == "/music")
        if volume["Type"] != "bind" or not volume["RW"]:
            sys.exit("Container: /music ist kein beschreibbarer Bind-Mount")
        source = volume["Source"]
    if (env.get("PUID"), env.get("PGID"), env.get("MUSIC_DIR")) != (uid, gid, "/music"):
        sys.exit("PUID/PGID oder MUSIC_DIR weichen ab")
    if not source.startswith("/") or "\n" in source:
        sys.exit("Ungültiger Staging-Pfad")
    print(source)


if __name__ == "__main__":
    try:
        if sys.argv[1] == "library":
            configured_library()
        else:
            mount(*sys.argv[1:])
    except (ValueError, KeyError, TypeError, AttributeError):
        sys.exit("MusicGrabber: ungültige Konfiguration oder kein eindeutiger /music-Mount")
