"""Add your own images to the dataset and submit only your changes.

The published dataset holds one ``catalog.json``. Uploading a whole local copy
would overwrite whatever others merged since your download, so a submission
carries only the difference between your local dataset and the pinned
revision you downloaded, applied to the current ``main`` of the dataset
repository. An entry that someone else changed meanwhile is a conflict, unless
``main`` already holds exactly your version.

``sync`` moves your download to the current ``main``: it replays your changes
onto it field by field, fetches the images you lack and moves the pin in
``research/dataset.json``.
"""

import hashlib
import json
from pathlib import Path
import shutil

from research.catalog import ROOT

from . import schema
from .store import CATALOG_NAME, VOCABULARY_NAME, write_json

IMAGE_FOLDER = "images"
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
DATASET_FILE = ROOT / "research/dataset.json"


def pinned_dataset():
    """``(repo_id, revision)`` that ``research.download`` fetched."""
    data = json.loads(DATASET_FILE.read_text(encoding="utf-8"))
    return data["repo_id"], data["revision"]


def remote_files(revision, repo_id=None):
    """``(catalog, vocabulary)`` of the dataset at ``revision`` (cached by
    huggingface_hub, so a known revision also works offline)."""
    from huggingface_hub import hf_hub_download

    repo_id = repo_id or pinned_dataset()[0]
    files = [
        json.loads(
            Path(
                hf_hub_download(
                    repo_id,
                    name,
                    repo_type="dataset",
                    revision=revision,
                    token=False,
                )
            ).read_text(encoding="utf-8")
        )
        for name in (CATALOG_NAME, VOCABULARY_NAME)
    ]
    return files[0], files[1]


def signed_in():
    """Whether a Hugging Face token is stored (``hf auth login``)."""
    from huggingface_hub import get_token

    return get_token() is not None


# Adding images ----------------------------------------------------------------


def new_entry(path, image, digest, *, label, content, source):
    return {
        "id": digest[:16],
        "image": image,
        "image_sha256": digest,
        "label": label,
        "techniques": [],
        "goal": [],
        "obfuscation": [],
        "evidence": [],
        "content": content,
        "payload": None,
        "cases": [],
        "ocr_reference": None,
        "source": {
            "dataset": source["dataset"],
            "repository": source.get("repository"),
            "sample_id": f"{source['dataset']}:{Path(path).stem}",
            "license": source["license"],
            "provenance": source["provenance"],
            "content_group_id": None,
        },
        "migrated_from": {},
        "curation": {
            "reviewed": False,
            "decision": "keep",
            "reason": None,
            "duplicate_of": None,
        },
    }


def add_images(paths, directory, *, label, content, source):
    """Copy images into ``directory/images`` and add one unreviewed entry each.

    Returns ``(added, skipped)``; an image whose bytes are already in the
    dataset is skipped with the id it has there."""
    directory = Path(directory)
    catalog = json.loads((directory / CATALOG_NAME).read_text(encoding="utf-8"))
    vocabulary = json.loads((directory / VOCABULARY_NAME).read_text(encoding="utf-8"))
    for key in ("dataset", "license", "provenance"):
        if not str(source.get(key) or "").strip():
            raise ValueError(f"Give the image {key} (see --help).")
    by_hash = {entry["image_sha256"]: entry["id"] for entry in catalog}
    added, skipped, planned = [], [], []
    for path in map(Path, paths):
        suffix = path.suffix.lower()
        if suffix not in IMAGE_SUFFIXES:
            raise ValueError(f"{path}: use a PNG, JPEG or WEBP image.")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in by_hash:
            skipped.append((str(path), by_hash[digest]))
            continue
        image = f"{IMAGE_FOLDER}/{digest[:16]}{'.jpg' if suffix == '.jpeg' else suffix}"
        entry = new_entry(
            path, image, digest, label=label, content=content, source=source
        )
        by_hash[digest] = entry["id"]
        planned.append((path, entry))
    ids = {entry["id"] for entry in catalog} | {e["id"] for _, e in planned}
    problems = [
        f"{entry['id']}: {message}"
        for _, entry in planned
        for message in schema.entry_errors(entry, vocabulary, ids)
    ]
    if problems:
        raise ValueError("; ".join(problems))
    (directory / IMAGE_FOLDER).mkdir(exist_ok=True)
    for path, entry in planned:
        shutil.copyfile(path, directory / entry["image"])
        added.append(entry)
    if added:
        write_json(directory / CATALOG_NAME, [*catalog, *added])
    return added, skipped


# Changes and submission -------------------------------------------------------


def published(catalog):
    """The entries a dataset revision publishes: kept ones, by id."""
    return {
        entry["id"]: entry
        for entry in catalog
        if entry["curation"]["decision"] != "drop"
    }


def changes(local, pinned):
    """Your changes: ids ``added``, ``changed`` and ``removed`` (dropped or
    deleted locally) relative to the downloaded revision."""
    mine, base = published(local), published(pinned)
    return {
        "added": [key for key in mine if key not in base],
        "changed": [key for key in mine if key in base and mine[key] != base[key]],
        "removed": [key for key in base if key not in mine],
    }


def merge(local, pinned, main):
    """Apply your changes to ``main``; returns ``(catalog, conflicts)``."""
    found = changes(local, pinned)
    mine, base, current = published(local), published(pinned), published(main)
    conflicts = []
    for key in found["changed"] + found["removed"]:
        # Unchanged on main, or main already holds your version (merged).
        if current.get(key) not in (base[key], mine.get(key)):
            conflicts.append(f"{key}: changed on the dataset since your download")
    for key in found["added"]:
        if key in current and current[key] != mine[key]:
            conflicts.append(f"{key}: added on the dataset by someone else")
    merged = []
    for entry in main:
        key = entry["id"]
        if key in found["removed"]:
            continue
        merged.append(mine[key] if key in found["changed"] else entry)
    known = {entry["id"] for entry in merged}
    merged += [mine[key] for key in found["added"] if key not in known]
    return merged, conflicts


def removed(entry):
    return entry is None or entry["curation"]["decision"] == "drop"


def merge_fields(key, mine, base, theirs):
    """One entry changed on both sides: fields only one side changed merge."""
    merged, clashes = {}, []
    for field in {**base, **mine, **theirs}:
        values = [side.get(field) for side in (mine, base, theirs)]
        ours, original, other = values
        if ours == original or ours == other:
            merged[field] = other
        elif other == original:
            merged[field] = ours
        else:
            clashes.append(field)
    conflict = f"{key}: {', '.join(sorted(clashes))} changed on both sides"
    return merged, conflict if clashes else None


def rebase(local, pinned, main):
    """Your changes replayed onto ``main``; returns ``(catalog, conflicts)``.

    Per entry and field: what only you changed stays, what only ``main``
    changed is taken, a field both changed differently is a conflict. An
    entry dropped locally and removed on ``main`` is the same decision."""
    mine = {entry["id"]: entry for entry in local}
    base = {entry["id"]: entry for entry in pinned}
    theirs = {entry["id"]: entry for entry in main}
    order = [entry["id"] for entry in main]
    order += [key for key in mine if key not in theirs]
    catalog, conflicts = [], []
    for key in order:
        ours, original, other = mine.get(key), base.get(key), theirs.get(key)
        if ours == original or ours == other:
            result = other
        elif other == original:
            result = ours
        elif removed(ours) and removed(other):
            result = other
        elif ours is None or other is None or original is None:
            conflicts.append(f"{key}: removed on one side and edited on the other")
            continue
        else:
            result, conflict = merge_fields(key, ours, original, other)
            if conflict:
                conflicts.append(conflict)
                continue
        if result is not None:
            catalog.append(result)
    return catalog, conflicts


def merge_vocabulary(local, pinned, main):
    if local == pinned or local == main:
        return main, []
    if main != pinned:
        return main, [
            "vocabulary.json: changed both locally and on the dataset; "
            "download the new revision and add your values again"
        ]
    return local, []


def submission(directory, pinned, main):
    """Everything an upload sends, without sending it."""
    directory = Path(directory)
    local = json.loads((directory / CATALOG_NAME).read_text(encoding="utf-8"))
    vocabulary = json.loads((directory / VOCABULARY_NAME).read_text(encoding="utf-8"))
    errors, _ = schema.validate(local, vocabulary, directory)
    if errors:
        raise ValueError(
            f"Fix {len(errors)} validation errors first: "
            "uv run python -m research.curation validate"
        )
    catalog, conflicts = merge(local, pinned[0], main[0])
    words, vocabulary_conflicts = merge_vocabulary(vocabulary, pinned[1], main[1])
    found = changes(local, pinned[0])
    entries = published(local)
    base = published(pinned[0])
    return {
        "changes": found,
        "conflicts": conflicts + vocabulary_conflicts,
        "catalog": catalog,
        "vocabulary": words,
        "vocabulary_changed": words != main[1],
        # Everything you changed is on main already, for example merged.
        "nothing_new": catalog == main[0] and words == main[1],
        "images": [entries[key]["image"] for key in found["added"]],
        "deleted_images": [base[key]["image"] for key in found["removed"]],
    }


def sync(directory):
    """Move your download to the current ``main`` and keep your changes.

    Writes nothing when an entry or the vocabulary conflicts."""
    from huggingface_hub import HfApi, hf_hub_download

    directory = Path(directory)
    repo_id, revision = pinned_dataset()
    main_revision = HfApi().dataset_info(repo_id, revision="main").sha
    if main_revision == revision:
        return {"revision": revision, "updated": False, "conflicts": []}
    local = json.loads((directory / CATALOG_NAME).read_text(encoding="utf-8"))
    vocabulary = json.loads((directory / VOCABULARY_NAME).read_text(encoding="utf-8"))
    pinned = remote_files(revision, repo_id)
    main = remote_files(main_revision, repo_id)
    catalog, conflicts = rebase(local, pinned[0], main[0])
    words, vocabulary_conflicts = merge_vocabulary(vocabulary, pinned[1], main[1])
    conflicts += vocabulary_conflicts
    if conflicts:
        return {"revision": revision, "updated": False, "conflicts": conflicts}
    fetched = 0
    for entry in catalog:
        if not (directory / entry["image"]).is_file():
            hf_hub_download(
                repo_id,
                entry["image"],
                repo_type="dataset",
                revision=main_revision,
                local_dir=directory,
                token=False,
            )
            fetched += 1
    kept = {entry["image"] for entry in catalog}
    for entry in local:
        if entry["image"] not in kept:
            (directory / entry["image"]).unlink(missing_ok=True)
    write_json(directory / CATALOG_NAME, catalog)
    write_json(directory / VOCABULARY_NAME, words)
    DATASET_FILE.write_text(
        json.dumps({"repo_id": repo_id, "revision": main_revision}, indent=2) + "\n",
        encoding="utf-8",
    )
    yours = changes(catalog, main[0])
    return {
        "revision": main_revision,
        "updated": True,
        "conflicts": [],
        "images": fetched,
        "yours": {name: len(keys) for name, keys in yours.items()},
    }


def upload(directory, message, *, dry_run=False):
    """Open a pull request on the dataset with only your changes."""
    from huggingface_hub import CommitOperationAdd, CommitOperationDelete, HfApi

    repo_id, revision = pinned_dataset()
    api = HfApi()
    main_revision = api.dataset_info(repo_id, revision="main").sha
    data = submission(
        directory, remote_files(revision, repo_id), remote_files(main_revision, repo_id)
    )
    data["main_revision"] = main_revision
    found = data["changes"]
    if not any(found.values()):
        raise ValueError("Nothing to submit: no changes since your download.")
    if data["conflicts"] or dry_run:
        return data
    if data["nothing_new"]:
        raise ValueError("Nothing new: main already holds your changes. Sync first.")
    directory = Path(directory)
    operations = [
        CommitOperationAdd(
            CATALOG_NAME,
            (json.dumps(data["catalog"], ensure_ascii=False, indent=2) + "\n").encode(),
        ),
        *[
            CommitOperationAdd(image, str(directory / image))
            for image in data["images"]
        ],
        *[CommitOperationDelete(image) for image in data["deleted_images"]],
    ]
    if data["vocabulary_changed"]:
        operations.append(
            CommitOperationAdd(
                VOCABULARY_NAME,
                (
                    json.dumps(data["vocabulary"], ensure_ascii=False, indent=2) + "\n"
                ).encode(),
            )
        )
    commit = api.create_commit(
        repo_id,
        operations,
        commit_message=message,
        repo_type="dataset",
        create_pr=True,
        parent_commit=main_revision,
    )
    data["pull_request"] = commit.pr_url
    return data
