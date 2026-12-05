"""A project's own images: files its build on GitHub made, checked before Docker sees them.

A project's workflow builds its image to a file (`outputs: type=docker`) tagged
golem.local/<slug>:<commit> and uploads it as a build artifact named `golem-image`. The deployer
downloads the artifact for the commit it is deploying, and loads the file into Docker. Nothing is
pushed to the box, and there is no registry.

This is part of the security boundary. `docker load` restores every name a file carries, so an
unchecked file could replace nginx, or another project's image, on the box. So the names are
read out of the file here first, and it's an allow-list: a file may name only this project's
images at this commit, and may be nothing but what buildx writes. Every refusal says what a
worker can do about it.

An image file states its names in two places, and which one Docker reads depends on how Docker
stores images: `manifest.json` (RepoTags; the classic store) and `index.json` (each manifest's
`io.containerd.image.name`; the containerd store). Both are checked, and they must agree.
"""

from __future__ import annotations

import json
import posixpath
import re
import stat
import tarfile
import zipfile
import zlib
from pathlib import Path

from .validate import OWN_IMAGE_RE, Rejected, own_image

ARTIFACT = "golem-image"  # the artifact a commit's build leaves its image files in
MAX_MB = 2048  # of image files in one artifact, unless DEPLOYER_IMAGE_MAX_MB says otherwise
FILE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.tar")  # an image file's name in the artifact
LISTS = ("manifest.json", "index.json", "repositories")  # where a file can state its names
MAX_LIST_BYTES = 2**20  # of one of those: they're a few hundred bytes
MAX_MEMBERS = 20_000  # entries in one image file: a layer each, and little else
FULL_NAME = "io.containerd.image.name"
REF_NAME = "org.opencontainers.image.ref.name"
HOW = "build it with outputs: type=docker"
CHUNK = 2**20


def allowed(slug: str) -> str:
    """What a file may name, in words, for a refusal."""
    return f"{own_image(slug)}:<commit> and {own_image(slug, '<name>')}:<commit>"


def is_allowed(slug: str, sha: str, name: object) -> bool:
    """Whether `name` is one of the project's own images at this commit, exactly."""
    found = OWN_IMAGE_RE.fullmatch(name) if isinstance(name, str) else None
    return bool(found) and found["slug"] == slug and found["pin"] == f":{sha}"


def unpack(artifact: Path, folder: Path, max_bytes: int = MAX_MB * 2**20) -> list[Path]:
    """The image files in a downloaded artifact (a zip), written into `folder`, which is the
    deployer's own and empty. Only .tar files at the artifact's top level, plainly named, and no
    more than `max_bytes` of them, counted as they're written and not as the zip claims. A
    refusal can leave files behind in `folder`: the caller removes it either way."""
    try:
        archive = zipfile.ZipFile(artifact)
    except (zipfile.BadZipFile, OSError):
        raise Rejected(["the image artifact isn't a zip file: upload it with actions/upload-artifact"]) from None
    with archive:
        entries = archive.infolist()
        for entry in entries:
            linked = stat.S_ISLNK(entry.external_attr >> 16)
            if entry.is_dir() or linked or not FILE_RE.fullmatch(entry.filename):
                raise Rejected([f"the artifact may hold only .tar files at its top level (found `{entry.filename[:200]}`)"])
        if len({entry.filename for entry in entries}) != len(entries):
            raise Rejected(["the artifact holds two files of one name"])
        if not entries:
            raise Rejected([f"the artifact holds no image file; upload the .tar the build wrote ({HOW},dest=image.tar)"])
        claimed = sum(entry.file_size for entry in entries)
        if claimed > max_bytes:
            raise Rejected([_too_big(claimed, max_bytes)])
        written, files = 0, []
        for entry in entries:
            target = folder / entry.filename  # FILE_RE: a plain name, so always inside the folder
            files.append(target)
            try:
                with archive.open(entry) as source, target.open("xb") as out:
                    while chunk := source.read(CHUNK):
                        written += len(chunk)
                        if written > max_bytes:
                            raise Rejected([f"image is over the cap of {max_bytes // 2**20} MB once unpacked"])
                        out.write(chunk)
            except (zipfile.BadZipFile, zlib.error, EOFError, OSError, NotImplementedError, RuntimeError):
                raise Rejected([f"{entry.filename} can't be read out of the artifact: upload it again"]) from None
    return files


def _too_big(size: int, cap: int) -> str:
    return f"image is {-(-size // 2**20)} MB, over the cap of {cap // 2**20} MB"


def names(path: Path, slug: str, sha: str) -> list[str]:
    """The images a file would give Docker, having checked it is an image file as buildx writes
    one and names only this project's images at this commit, the same in every place it lists
    them. Rejected otherwise, with the reason."""
    file = path.name
    unreadable = Rejected([f"{file} is not an image file Docker can load ({HOW})"])
    lists: dict[str, object] = {}
    try:
        with tarfile.open(path, "r:") as tar:  # plain tar only: what Docker is given is what was read
            for count, member in enumerate(tar, start=1):
                name = posixpath.normpath(member.name)
                climbs = member.name.startswith("/") or name == ".." or name.startswith("../")
                if count > MAX_MEMBERS or climbs or not (member.isreg() or member.isdir()):
                    raise unreadable  # a link, a device, or a path out of the file's own tree
                if name in LISTS:
                    if name in lists or not member.isreg() or member.size > MAX_LIST_BYTES:
                        raise unreadable  # listed twice: which one Docker reads isn't ours to guess
                    lists[name] = json.load(tar.extractfile(member))
    except (tarfile.TarError, ValueError, OSError, EOFError, RecursionError):
        raise unreadable from None
    if "manifest.json" not in lists:
        raise unreadable
    try:
        # manifest.json first: it states a name as the build tagged it, which is how to refuse it.
        stated = {where: _stated(where, lists[where]) for where in LISTS if where in lists}
    except (AttributeError, KeyError, TypeError):
        raise unreadable from None
    for found in stated.values():
        for name in found:
            if not is_allowed(slug, sha, name):
                raise Rejected([f"{file} names `{str(name)[:200]}`; it may name only {allowed(slug)}"])
    if len({frozenset(found) for found in stated.values()}) > 1 or any(len(set(found)) != len(found) for found in stated.values()):
        raise Rejected([f"{file} lists its images in two ways that differ"])
    if not stated["manifest.json"]:
        raise Rejected([f"{file} names no image; tag it {own_image(slug)}:<commit>"])
    return sorted(stated["manifest.json"])


def _stated(where: str, data: object) -> list[object]:
    """The names one of a file's lists states. Anything not shaped as buildx writes it raises."""
    if where == "manifest.json":  # [{"RepoTags": [...], ...}]: the classic store's
        if not isinstance(data, list):
            raise TypeError
        return [tag for entry in data for tag in (entry.get("RepoTags") or [])]
    if where == "repositories":  # {"name": {"tag": "layer"}}: the oldest form
        return [f"{name}:{tag}" for name, tags in data.items() for tag in tags]
    found = []  # index.json: {"manifests": [{"annotations": {...}}]}: the containerd store's
    for entry in data["manifests"]:
        notes = entry.get("annotations") or {}
        full = notes.get(FULL_NAME)
        if not isinstance(full, str):
            # An image with no full name: what Docker would call it isn't said here. Shown as it
            # is, so it's refused by name.
            found.append(notes.get(REF_NAME) if REF_NAME in notes else "an image with no name")
            continue
        found.append(full)
        if REF_NAME in notes and notes[REF_NAME] != full.rpartition(":")[2]:
            found.append(notes[REF_NAME])  # a second name for it that isn't its own tag: refused by name
    return found


def missing(slug: str, sha: str, project_images: dict[str, str], held: list[str]) -> list[str]:
    """A reason for each of the compose file's own images that the commit's build didn't make."""
    return [
        f"service `{service}`: image `{image}` isn't in this commit's build"
        for service, image in project_images.items()
        if (own := OWN_IMAGE_RE.fullmatch(image)) and own["slug"] == slug and not own["pin"] and f"{image}:{sha}" not in held
    ]
