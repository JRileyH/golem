"""Reading an image file before Docker does: what a commit's build may hand the box.

The files are made here in the shape buildx writes them (`outputs: type=docker`), as read from a
real one: blobs/, index.json, manifest.json and oci-layout, with the names in manifest.json's
RepoTags and in index.json's io.containerd.image.name.
"""

import io
import json
import struct
import tarfile
import zipfile
from pathlib import Path

import pytest

from deployer import images
from deployer.validate import Rejected

SHA = "0123456789abcdef0123456789abcdef01234567"
OTHER_SHA = "f" * 40
OWN = f"golem.local/hello:{SHA}"
WORKER = f"golem.local/hello/worker:{SHA}"
MAY = "it may name only golem.local/hello:<commit> and golem.local/hello/<name>:<commit>"
NOT_AN_IMAGE = "image.tar is not an image file Docker can load (build it with outputs: type=docker)"
DIGEST = "sha256:" + "9" * 64
MB = 2**20


def full(name: str) -> str:
    """A name as buildx writes it into index.json: a short one gets Docker Hub's in front."""
    return name if "/" in name.split(":")[0] and "." in name.split("/")[0] else f"docker.io/library/{name}"


def index_of(names: list[str]) -> dict:
    return {
        "schemaVersion": 2,
        "mediaType": "application/vnd.oci.image.index.v1+json",
        "manifests": [
            {
                "mediaType": "application/vnd.oci.image.manifest.v1+json",
                "digest": DIGEST,
                "size": 669,
                "annotations": {images.FULL_NAME: full(name), images.REF_NAME: name.rpartition(":")[2]},
                "platform": {"architecture": "arm64", "os": "linux"},
            }
            for name in names
        ],
    }


def manifest_of(names: list[str] | None) -> list[dict]:
    return [{"Config": "blobs/sha256/" + "8" * 64, "RepoTags": names, "Layers": ["blobs/sha256/" + "3" * 64]}]


def add(tar: tarfile.TarFile, name: str, data: bytes = b"", kind: bytes = tarfile.REGTYPE, link: str = "") -> None:
    info = tarfile.TarInfo(name)
    info.type, info.linkname, info.size = kind, link, len(data) if kind == tarfile.REGTYPE else 0
    tar.addfile(info, io.BytesIO(data) if kind == tarfile.REGTYPE else None)


def image_file(folder: Path, tags=(OWN,), *, name="image.tar", manifest="tags", index="tags", extra=(), mode="w") -> Path:
    """An image file. `manifest` and `index` are what each list states: "tags" (the same names),
    None (no such list), or the JSON itself. `extra` is more entries: (name, bytes, kind, link)."""
    path = folder / name
    with tarfile.open(path, mode) as tar:
        add(tar, "blobs", kind=tarfile.DIRTYPE)
        add(tar, "blobs/sha256", kind=tarfile.DIRTYPE)
        add(tar, "blobs/sha256/" + "3" * 64, b"a layer")
        if index is not None:
            add(tar, "index.json", json.dumps(index_of(list(tags)) if index == "tags" else index).encode())
        if manifest is not None:
            add(tar, "manifest.json", json.dumps(manifest_of(list(tags)) if manifest == "tags" else manifest).encode())
        add(tar, "oci-layout", b'{"imageLayoutVersion":"1.0.0"}')
        for entry in extra:
            add(tar, *entry)
    return path


def refused(path: Path, slug="hello", sha=SHA) -> list[str]:
    with pytest.raises(Rejected) as excinfo:
        images.names(path, slug, sha)
    return excinfo.value.reasons


# --- The names a file states ----------------------------------------------------------------


def test_a_builds_image_file_gives_its_one_name(tmp_path):
    assert images.names(image_file(tmp_path), "hello", SHA) == [OWN]


def test_one_file_may_hold_the_project_and_its_second_image(tmp_path):
    assert images.names(image_file(tmp_path, [WORKER, OWN]), "hello", SHA) == [WORKER, OWN]


def test_a_file_from_a_classic_docker_has_only_the_one_list(tmp_path):
    assert images.names(image_file(tmp_path, index=None), "hello", SHA) == [OWN]


@pytest.mark.parametrize(
    "name",
    [
        "nginx:latest",  # the worst case: a file that would replace an image other projects run
        "postgres:18",
        f"golem.local/trees:{SHA}",  # another project's
        f"golem.local/hello-2:{SHA}",  # a slug that only starts with this one
        f"golem.local/hello:{OTHER_SHA}",  # this project's, at another commit: a kept release's
        "golem.local/hello:latest",
        "golem.local/hello",
        f"golem.local/hello/a/b:{SHA}",
        f"Golem.local/hello:{SHA}",
        f"docker.io/golem.local/hello:{SHA}",
        f"golem.local/hello:{SHA}@sha256:{'a' * 64}",
        f"golem.local/hello:{SHA}\n",
        f"ghcr.io/unlaunched/hello:{SHA}",
    ],
)
def test_a_file_may_name_only_the_projects_images_at_this_commit(tmp_path, name):
    assert refused(image_file(tmp_path, [name])) == [f"image.tar names `{name}`; {MAY}"]
    assert refused(image_file(tmp_path, [OWN, name], name="two.tar")) == [f"two.tar names `{name}`; {MAY}"]


def test_the_reason_names_the_project_being_deployed(tmp_path):
    assert refused(image_file(tmp_path), slug="trees") == [
        f"image.tar names `{OWN}`; it may name only golem.local/trees:<commit> and golem.local/trees/<name>:<commit>"
    ]
    assert refused(image_file(tmp_path), sha=OTHER_SHA) == [f"image.tar names `{OWN}`; {MAY}"]


@pytest.mark.parametrize("hidden_in", ["manifest", "index"])
def test_a_name_in_either_list_is_refused_whichever_docker_would_read(tmp_path, hidden_in):
    """The classic store reads manifest.json and the containerd store index.json: a file that
    looks right in one and names nginx in the other is refused by that name."""
    lists = {"manifest": manifest_of([OWN]), "index": index_of([OWN])}
    lists[hidden_in] = manifest_of(["nginx:latest"]) if hidden_in == "manifest" else index_of(["nginx:latest"])
    said = "nginx:latest" if hidden_in == "manifest" else "docker.io/library/nginx:latest"
    assert refused(image_file(tmp_path, **lists)) == [f"image.tar names `{said}`; {MAY}"]


def test_the_oldest_list_is_checked_too(tmp_path):
    repositories = ("repositories", json.dumps({"nginx": {"latest": "abc"}}).encode())
    assert refused(image_file(tmp_path, extra=[repositories])) == [f"image.tar names `nginx:latest`; {MAY}"]
    agreeing = ("repositories", json.dumps({"golem.local/hello": {SHA: "abc"}}).encode())
    assert images.names(image_file(tmp_path, extra=[agreeing]), "hello", SHA) == [OWN]


@pytest.mark.parametrize(
    "notes",
    [
        {images.FULL_NAME: OWN, images.REF_NAME: "nginx:latest"},  # a second name that isn't its own tag
        {images.REF_NAME: "nginx:latest"},  # no full name: only the one a store may make a name of
        {},  # no name at all
        {images.FULL_NAME: 7},
    ],
)
def test_an_index_entry_must_state_one_full_name(tmp_path, notes):
    index = index_of([OWN])
    index["manifests"].append({**index["manifests"][0], "annotations": notes})
    said = notes.get(images.REF_NAME, "an image with no name")
    assert refused(image_file(tmp_path, index=index)) == [f"image.tar names `{said}`; {MAY}"]


@pytest.mark.parametrize(
    ("manifest", "index"),
    [
        (manifest_of([OWN]), index_of([WORKER])),  # each allowed, but not the same images
        (manifest_of([OWN, WORKER]), index_of([OWN])),
        (manifest_of([OWN]), index_of([])),
        (manifest_of([OWN, OWN]), index_of([OWN])),  # one name twice: which image gets it?
        (manifest_of([OWN]) + manifest_of([OWN]), index_of([OWN])),
    ],
)
def test_the_lists_must_agree(tmp_path, manifest, index):
    assert refused(image_file(tmp_path, manifest=manifest, index=index)) == ["image.tar lists its images in two ways that differ"]


@pytest.mark.parametrize("tags", [[], None])
def test_a_file_must_name_an_image(tmp_path, tags):
    path = image_file(tmp_path, manifest=manifest_of(tags), index=None)
    assert refused(path) == ["image.tar names no image; tag it golem.local/hello:<commit>"]
    assert refused(image_file(tmp_path, [], name="none.tar")) == ["none.tar names no image; tag it golem.local/hello:<commit>"]


# --- Being an image file at all ---------------------------------------------------------------


def test_a_file_that_is_no_tar_is_refused(tmp_path):
    for content in (b"", b"not a tar", b"\x00" * 4096, b"PK\x03\x04" + b"\x00" * 600):
        path = tmp_path / "image.tar"
        path.write_bytes(content)
        assert refused(path) == [NOT_AN_IMAGE]


def test_a_compressed_tar_is_refused(tmp_path):
    """What's read here must be what Docker is given, byte for byte: no second way to unwrap it."""
    assert refused(image_file(tmp_path, mode="w:gz")) == [NOT_AN_IMAGE]


def test_a_tar_that_is_no_image_is_refused(tmp_path):
    assert refused(image_file(tmp_path, manifest=None)) == [NOT_AN_IMAGE]  # an OCI layout alone: no names Docker's classic store reads
    assert refused(image_file(tmp_path, manifest=None, index=None, name="b.tar")) == [NOT_AN_IMAGE.replace("image.tar", "b.tar")]


@pytest.mark.parametrize(
    "manifest",
    [{"RepoTags": [OWN]}, "nginx:latest", 7, None, [OWN], [[OWN]], [{"RepoTags": 7}], [None]],
)
def test_a_manifest_of_another_shape_is_refused(tmp_path, manifest):
    extra = [("manifest.json", json.dumps(manifest).encode())]
    assert refused(image_file(tmp_path, manifest=None, index=None, extra=extra)) == [NOT_AN_IMAGE]


@pytest.mark.parametrize("index", [[], "x", 7, {}, {"manifests": 7}, {"manifests": ["x"]}, {"manifests": [{"annotations": "x"}]}])
def test_an_index_of_another_shape_is_refused(tmp_path, index):
    assert refused(image_file(tmp_path, index=index)) == [NOT_AN_IMAGE]


def test_json_that_does_not_parse_is_refused(tmp_path):
    for name in ("manifest.json", "index.json"):
        kept = {"manifest": None} if name == "manifest.json" else {"index": None}
        path = image_file(tmp_path, **kept, extra=[(name, b"[{")])
        assert refused(path) == [NOT_AN_IMAGE]


@pytest.mark.parametrize("name", ["manifest.json", "index.json", "./manifest.json", "blobs/../manifest.json", "repositories"])
def test_a_list_stated_twice_is_refused(tmp_path, name):
    """Two manifest.json entries: one would be read here and, maybe, the other by Docker."""
    extra = [(name, json.dumps(manifest_of(["nginx:latest"])).encode())] * (2 if name == "repositories" else 1)
    assert refused(image_file(tmp_path, extra=extra)) == [NOT_AN_IMAGE]


@pytest.mark.parametrize(
    "entry",
    [
        ("blobs/sha256/link", b"", tarfile.SYMTYPE, "/var/run/docker.sock"),
        ("manifest.json", b"", tarfile.SYMTYPE, "blobs/sha256/x"),
        ("blobs/sha256/hard", b"", tarfile.LNKTYPE, "manifest.json"),
        ("dev", b"", tarfile.CHRTYPE, ""),
        ("pipe", b"", tarfile.FIFOTYPE, ""),
        ("../outside", b"x"),
        ("blobs/../../outside", b"x"),
        ("/etc/passwd", b"x"),
        ("..", b"", tarfile.DIRTYPE, ""),
    ],
)
def test_links_devices_and_paths_out_of_the_file_are_refused(tmp_path, entry):
    assert refused(image_file(tmp_path, extra=[entry])) == [NOT_AN_IMAGE]


def test_a_list_too_big_to_be_one_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(images, "MAX_LIST_BYTES", 64)
    assert refused(image_file(tmp_path)) == [NOT_AN_IMAGE]


def test_a_file_of_too_many_entries_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(images, "MAX_MEMBERS", 5)
    assert refused(image_file(tmp_path)) == [NOT_AN_IMAGE]


def test_reading_a_file_writes_nothing(tmp_path):
    path = image_file(tmp_path, extra=[("blobs/sha256/big", b"x" * 4096)])
    images.names(path, "hello", SHA)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["image.tar"]


# --- What the compose file asks of the build ----------------------------------------------------


def test_every_own_image_the_compose_file_names_must_be_in_the_build():
    project_images = {"web": "golem.local/hello", "worker": "golem.local/hello/worker", "db": "postgres:18"}
    assert images.missing("hello", SHA, project_images, [OWN, WORKER]) == []
    assert images.missing("hello", SHA, project_images, [OWN]) == ["service `worker`: image `golem.local/hello/worker` isn't in this commit's build"]
    assert images.missing("hello", SHA, project_images, [f"golem.local/hello:{OTHER_SHA}"]) == [
        "service `web`: image `golem.local/hello` isn't in this commit's build",
        "service `worker`: image `golem.local/hello/worker` isn't in this commit's build",
    ]
    assert images.missing("hello", SHA, {"db": "postgres:18"}, []) == []  # a project of official images needs no build


# --- The artifact: a zip of image files ---------------------------------------------------------


def artifact(folder: Path, files: dict[str, bytes], name="artifact.zip", links=()) -> Path:
    path = folder / name
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for filename, data in files.items():
            info = zipfile.ZipInfo(filename)
            if filename in links:
                info.external_attr = 0o120777 << 16  # a symbolic link, as zip records one
            z.writestr(info, data, zipfile.ZIP_DEFLATED)
    return path


def out(tmp_path: Path) -> Path:
    folder = tmp_path / "out"
    folder.mkdir()
    return folder


def unpack_refused(path: Path, folder: Path, cap=images.MAX_MB * MB) -> list[str]:
    with pytest.raises(Rejected) as excinfo:
        images.unpack(path, folder, cap)
    return excinfo.value.reasons


def test_an_artifacts_image_files_are_unpacked(tmp_path):
    folder = out(tmp_path)
    files = images.unpack(artifact(tmp_path, {"image.tar": b"one", "worker.tar": b"two"}), folder)
    assert files == [folder / "image.tar", folder / "worker.tar"]
    assert [f.read_bytes() for f in files] == [b"one", b"two"]
    assert sorted(p.name for p in folder.iterdir()) == ["image.tar", "worker.tar"]


@pytest.mark.parametrize(
    "name",
    ["dir/x", "dir/image.tar", "../image.tar", "/image.tar", "image.tar.gz", "image.tgz", "notes.txt", ".tar", ".hidden.tar", "image .tar", "a\\b.tar", "image.tar/"],
)
def test_an_artifact_may_hold_only_tar_files_at_its_top_level(tmp_path, name):
    folder = out(tmp_path)
    reasons = unpack_refused(artifact(tmp_path, {"image.tar": b"ok", name: b"x"}), folder)
    assert reasons == [f"the artifact may hold only .tar files at its top level (found `{name}`)"]
    assert list(folder.iterdir()) == [] and sorted(p.name for p in tmp_path.iterdir()) == ["artifact.zip", "out"]  # nothing written, anywhere


def test_a_link_in_an_artifact_is_refused(tmp_path):
    path = artifact(tmp_path, {"image.tar": b"/var/run/docker.sock"}, links=["image.tar"])
    assert unpack_refused(path, out(tmp_path)) == ["the artifact may hold only .tar files at its top level (found `image.tar`)"]


def test_an_artifact_with_no_file_is_refused(tmp_path):
    assert unpack_refused(artifact(tmp_path, {}), out(tmp_path)) == [
        "the artifact holds no image file; upload the .tar the build wrote (build it with outputs: type=docker,dest=image.tar)"
    ]


def test_an_artifact_with_one_name_twice_is_refused(tmp_path):
    path = tmp_path / "artifact.zip"
    with zipfile.ZipFile(path, "w") as z, pytest.warns(UserWarning):
        z.writestr("image.tar", b"one")
        z.writestr("image.tar", b"two")
    assert unpack_refused(path, out(tmp_path)) == ["the artifact holds two files of one name"]


def test_an_artifact_that_is_no_zip_is_refused(tmp_path):
    path = tmp_path / "artifact.zip"
    path.write_bytes(b"<html>not found</html>")
    assert unpack_refused(path, out(tmp_path)) == ["the image artifact isn't a zip file: upload it with actions/upload-artifact"]


def test_images_over_the_cap_are_refused_before_anything_is_written(tmp_path):
    folder = out(tmp_path)
    path = artifact(tmp_path, {"image.tar": b"\0" * (2 * MB), "worker.tar": b"\0" * (MB + 1)})  # zeros: a few KB on GitHub
    assert unpack_refused(path, folder, cap=3 * MB) == ["image is 4 MB, over the cap of 3 MB"]
    assert list(folder.iterdir()) == []
    assert len(images.unpack(path, folder, 4 * MB)) == 2


def test_the_cap_is_in_megabytes_as_the_doc_states_it(tmp_path, monkeypatch):
    path = artifact(tmp_path, {"image.tar": b"x"})
    with zipfile.ZipFile(path) as z:
        entry = z.infolist()[0]
    entry.file_size = 2300 * MB
    monkeypatch.setattr(zipfile.ZipFile, "infolist", lambda self: [entry])
    assert unpack_refused(path, out(tmp_path)) == ["image is 2300 MB, over the cap of 2048 MB"]


def test_a_zip_that_understates_its_size_never_writes_past_the_cap(tmp_path):
    """The size a zip states is the uploader's word. 3 MB that says it's 1 KB: refused, and no
    more than the cap ever reaches the disk."""
    folder = out(tmp_path)
    data = bytearray(artifact(tmp_path, {"image.tar": b"\0" * (3 * MB)}).read_bytes())
    struct.pack_into("<L", data, data.find(b"PK\x03\x04") + 22, 1024)  # the size in the file's own header
    struct.pack_into("<L", data, data.find(b"PK\x01\x02") + 24, 1024)  # and in the zip's list of files
    lying = tmp_path / "lying.zip"
    lying.write_bytes(bytes(data))
    assert unpack_refused(lying, folder, cap=2 * MB) == ["image.tar can't be read out of the artifact: upload it again"]
    assert sum(p.stat().st_size for p in folder.iterdir()) <= 2 * MB


def test_bytes_are_counted_as_they_are_written(tmp_path, monkeypatch):
    """Should a zip ever unpack to more than it states, the count of what's written stops it."""
    folder = out(tmp_path)
    path = artifact(tmp_path, {"image.tar": b"\0" * (3 * MB)})
    real = zipfile.ZipFile.infolist

    def understated(self):
        entries = real(self)
        for entry in entries:
            entry.file_size = 1024
        return entries

    monkeypatch.setattr(zipfile.ZipFile, "infolist", understated)
    monkeypatch.setattr(zipfile.ZipFile, "open", lambda self, entry: io.BytesIO(b"\0" * (3 * MB)))
    assert unpack_refused(path, folder, cap=2 * MB) == ["image is over the cap of 2 MB once unpacked"]
    assert sum(p.stat().st_size for p in folder.iterdir()) <= 2 * MB


def test_a_damaged_artifact_is_refused(tmp_path):
    data = bytearray(artifact(tmp_path, {"image.tar": bytes(range(256)) * 64}).read_bytes())
    start = data.find(b"PK\x03\x04") + 30 + len("image.tar")
    data[start + 4 : start + 12] = b"\xff" * 8  # the file's packed bytes, spoiled
    damaged = tmp_path / "damaged.zip"
    damaged.write_bytes(bytes(data))
    assert unpack_refused(damaged, out(tmp_path)) == ["image.tar can't be read out of the artifact: upload it again"]
