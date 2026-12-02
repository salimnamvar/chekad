"""Compare archive payloads against reviewed source files and project metadata."""

import sys
import tarfile
import tomllib
import zipfile
from email.parser import BytesParser
from pathlib import Path


def _metadata(a_data: bytes, a_name: str, a_version: str, a_python: str, a_dependencies: tuple[str, ...]) -> bool:
    metadata = BytesParser().parsebytes(a_data)
    return (
        metadata["Name"] == a_name
        and metadata["Version"] == a_version
        and set(metadata["Requires-Python"].split(",")) == set(a_python.split(","))
        and {entry for entry in metadata.get_all("Requires-Dist", []) if ";" not in entry} == set(a_dependencies)
        and metadata["License-Expression"] == "Apache-2.0"
    )


def _wheel(
    a_file: Path, a_root: str, a_payload: dict[str, bytes], a_project: tuple[str, str, str, tuple[str, ...]]
) -> bool:
    info = f"{a_root}.dist-info"
    generated = {f"{info}/{part}" for part in ("METADATA", "WHEEL", "RECORD", "top_level.txt")}
    with zipfile.ZipFile(a_file) as archive:
        names = archive.namelist()
        valid = (
            len(names) == len(set(names))
            and set(names) == a_payload.keys() | generated
            and archive.testzip() is None
            and all(archive.read(path) == content for path, content in a_payload.items())
            and _metadata(archive.read(f"{info}/METADATA"), *a_project)
        )
    return valid


def _sdist(
    a_file: Path, a_root: str, a_payload: dict[str, bytes], a_project: tuple[str, str, str, tuple[str, ...]]
) -> bool:
    info = f"src/{a_project[0]}.egg-info"
    metadata_names = ("PKG-INFO", "SOURCES.txt", "dependency_links.txt", "requires.txt", "top_level.txt")
    generated = {
        "PKG-INFO",
        "setup.cfg",
        *(f"{info}/{part}" for part in metadata_names),
    }
    with tarfile.open(a_file) as archive:
        members = archive.getmembers()
        allowed = a_payload.keys() | generated
        directories = {str(parent) for path in allowed for parent in Path(path).parents}
        archive_paths = {f"{a_root}/{path}" for path in allowed}
        safe = all(
            (member.isdir() and (member.name == a_root or member.name.removeprefix(f"{a_root}/") in directories))
            or (member.isfile() and member.name in archive_paths)
            for member in members
        )
        files = {member.name.removeprefix(f"{a_root}/"): member for member in members if member.isfile()}
        valid = safe and len(members) == len({member.name for member in members}) and files.keys() == allowed
        if valid:
            for path, expected in a_payload.items():
                stream = archive.extractfile(files[path])
                valid = valid and stream is not None and stream.read() == expected
            metadata = archive.extractfile(files["PKG-INFO"])
            valid = valid and metadata is not None and _metadata(metadata.read(), *a_project)
    return valid


def main() -> None:
    """Check the two distributions for exact expected source payloads."""
    project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))["project"]
    name, version, python_version = (str(project[key]) for key in ("name", "version", "requires-python"))
    expected_metadata = (name, version, python_version, tuple(str(item) for item in project["dependencies"]))
    root = f"{name}-{version}"
    dist = Path(sys.argv[1])
    wheel = dist / f"{root}-py3-none-any.whl"
    sdist = dist / f"{root}.tar.gz"
    source_paths = sorted(Path(f"src/{name}").rglob("*.py")) + [Path(f"src/{name}/py.typed")]
    source = {path.as_posix(): path.read_bytes() for path in source_paths}
    wheel_payload = {path.removeprefix("src/"): content for path, content in source.items()}
    wheel_payload[f"{root}.dist-info/licenses/LICENSE"] = Path("LICENSE").read_bytes()
    source.update({path: Path(path).read_bytes() for path in ("LICENSE", "README.md", "pyproject.toml", "MANIFEST.in")})
    if (
        set(dist.iterdir()) != {wheel, sdist}
        or not _wheel(wheel, root, wheel_payload, expected_metadata)
        or not _sdist(sdist, root, source, expected_metadata)
    ):
        raise SystemExit("Distribution contents differ from the expected source and metadata")
    print(f"Verified {wheel.name} and {sdist.name}")


if __name__ == "__main__":
    main()
