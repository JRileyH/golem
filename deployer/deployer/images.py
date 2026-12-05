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
import shutil
import stat
import tarfile
import tempfile
import zipfile
import zlib
from pathlib import Path
from typing import TYPE_CHECKING

from . import compose
from .validate import OWN_IMAGE_RE, Project, Rejected, own_image

if TYPE_CHECKING:
    from .source import Source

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
# How many of a project's releases have their images kept in Docker, the live one included.
KEEP_DEFAULT, KEEP_MIN, KEEP_MAX = 3, 1, 20
KEEP_REASON = f"keep must be a whole number from {KEEP_MIN} to {KEEP_MAX}"
GOLEMS_OWN = frozenset({"golem", "golem-deployer"})  # golem's own images on ghcr.io: never a project's
DIGEST_RE = re.compile(r"sha256:[a-f0-9]{64}")


def project_of(repo: str, org: str) -> str:
    """The project an image is, by its repository: golem.local/<slug> and golem.local/<slug>/<name>,
    or, from before, ghcr.io/<org>/<slug> and anything under it. "" for every other image on the
    box: official ones, golem's own, anyone else's."""
    own = OWN_IMAGE_RE.fullmatch(repo)
    if own and not own["pin"]:
        return own["slug"]
    old = f"ghcr.io/{org}/"
    if org and repo.startswith(old):
        slug = repo[len(old) :].split("/")[0]
        return "" if slug in GOLEMS_OWN else slug
    return ""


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
            raise Rejected([too_big(claimed, max_bytes)])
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


def too_big(size: int, cap: int) -> str:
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
        if compose.is_own(slug, image) and f"{image}:{sha}" not in held
    ]


class Store:
    """The box's copies of projects' own images: Docker holds them, and this fetches the ones it
    lacks. Nothing here is kept as a file: an artifact is downloaded into a folder of the
    deployer's own, checked, loaded into Docker and deleted, whatever happens."""

    def __init__(self, source: Source, docker: compose.Docker, folder: Path, max_mb: int = MAX_MB, org: str = ""):
        self.source = source
        self.docker = docker
        self.folder = folder
        self.max_bytes = max_mb * 2**20
        self.org = org
        self.keep_path = folder.with_suffix(".json")  # beside the downloads' folder, not in it: sweep() empties that

    @property
    def keep(self) -> int:
        """How many of each project's releases have their images kept."""
        try:
            value = json.loads(self.keep_path.read_text())["keep"]
        except (OSError, ValueError, KeyError, TypeError):
            return KEEP_DEFAULT
        return value if isinstance(value, int) and KEEP_MIN <= value <= KEEP_MAX else KEEP_DEFAULT

    def set_keep(self, value: object) -> dict:
        """Set by the Architect in Settings, with the admin secret: no worker can. It takes
        effect at each project's next deploy."""
        if isinstance(value, bool) or not isinstance(value, int) or not KEEP_MIN <= value <= KEEP_MAX:
            raise Rejected([KEEP_REASON])
        compose.write_atomic(self.keep_path, json.dumps({"keep": value}))
        return {"keep": value}

    def prune(self, slug: str, keep: set[str]) -> list[str]:
        """Take from Docker every image of project `slug` whose tag is not one of the commits in
        `keep`: old releases, and whatever the project piled up on ghcr.io before. By name, never
        by id and never forced: an image two commits share stays while one of them is kept, and
        Docker refuses for one a container uses. No other project's image is looked at. The
        names that went."""
        removed = []
        for row in self.docker.images():
            if project_of(row["repo"], self.org) != slug or row["tag"] in keep:
                continue
            if row["tag"] and row["tag"] != "<none>":
                name = f"{row['repo']}:{row['tag']}"
            elif DIGEST_RE.fullmatch(row["digest"]):  # pulled, and its tag since moved on
                name = f"{row['repo']}@{row['digest']}"
            else:
                continue
            if self.docker.remove_image(name):
                removed.append(name)
        return removed

    def usage(self, slugs: list[str]) -> dict:
        """What is kept, and about what it weighs: each project's images in Docker and their
        size. About: images that share layers are counted in full."""
        ids: dict[str, set[str]] = {slug: set() for slug in slugs}
        for row in self.docker.images():
            slug = project_of(row["repo"], self.org)
            if slug in ids and row["id"]:
                ids[slug].add(row["id"])
        sizes = self.docker.image_sizes(sorted({image for found in ids.values() for image in found}))
        projects = [{"slug": slug, "images": len(found), "bytes": sum(sizes.get(image, 0) for image in found)} for slug, found in ids.items()]
        return {"keep": self.keep, "min": KEEP_MIN, "max": KEEP_MAX, "projects": projects, "bytes": sum(p["bytes"] for p in projects)}

    def sweep(self) -> None:
        """Delete what a deployer stopped mid-download left behind. At startup."""
        shutil.rmtree(self.folder, ignore_errors=True)

    def ensure(self, slug: str, sha: str, project: Project) -> str:
        """See that Docker holds every one of the project's own images the compose file names, at
        this commit. "" when it names none, "held" when Docker had them all already (a kept
        release: nothing is downloaded), "fetched" when they came from the commit's build."""
        wanted = compose.own_images(slug, sha, project)
        if not wanted:
            return ""
        if all(self.docker.image_id(name) for name in wanted):
            return "held"
        self.folder.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix=f"{slug}-", dir=self.folder))
        try:
            self.source.fetch_image(slug, sha, work / "artifact.zip", self.max_bytes)
            files_dir = work / "files"
            files_dir.mkdir()
            files = unpack(work / "artifact.zip", files_dir, self.max_bytes)
            (work / "artifact.zip").unlink()
            # Every file is read before any is loaded: a build is taken whole or not at all.
            stated = {file: names(file, slug, sha) for file in files}
            every = [name for found in stated.values() for name in found]
            for name in every:
                if every.count(name) > 1:
                    raise Rejected([f"two files in the artifact name `{name}`; one image, one file"])
            lacking = missing(slug, sha, project.images, every)
            if lacking:
                raise Rejected(lacking)
            for file, expected in stated.items():
                self.load(file, expected)
                file.unlink()
        finally:
            shutil.rmtree(work, ignore_errors=True)
        return "fetched"

    def load(self, file: Path, expected: list[str]) -> None:
        """Load one checked file, then hold Docker to what the file stated: a name it restored
        that the file didn't state is taken off again, and each stated name must be there."""
        try:
            loaded = self.docker.load(file)
        except compose.ComposeError as e:
            raise Rejected([f"Docker could not load {file.name}: {e.output.strip()[-300:]}"]) from None
        strangers = [name for name in loaded if name not in expected]
        for name in strangers:
            self.docker.remove_image(name)
        if strangers:
            raise Rejected([f"{file.name} gave Docker `{strangers[0]}`, which it does not state; removed again"])
        for name in expected:
            if not self.docker.image_id(name):
                raise Rejected([f"Docker does not hold `{name}` after loading {file.name}"])
