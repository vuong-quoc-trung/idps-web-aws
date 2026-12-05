"""Publish write-once research metadata and resume only fully attested fits."""

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import tempfile

import numpy as np


def digest(path):
    with path.open("rb") as reader:
        return hashlib.file_digest(reader, "sha256").hexdigest()


def scalar(value):
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(f"Unsupported checkpoint metadata type: {type(value).__name__}")


@contextmanager
def exclusive_run(directory):
    fd = os.open(directory / ".runner.lock", os.O_CREAT | os.O_NOFOLLOW | os.O_RDWR, 0o600)
    with os.fdopen(fd, "rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def publish_file(path, write):
    """Publish a durable complete file without replacing an existing artifact."""
    fd, name = tempfile.mkstemp(prefix=".partial-", dir=path.parent)
    os.close(fd)
    tmp = Path(name)
    try:
        write(tmp)
        with tmp.open("rb") as handle:
            os.fsync(handle.fileno())
        os.link(tmp, path)
        parent_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent_fd)
        finally:
            os.close(parent_fd)
    finally:
        tmp.unlink(missing_ok=True)


def publish_json(path, value, *, verify_existing=False):
    payload = (json.dumps(value, default=scalar, allow_nan=False, indent=2, sort_keys=True) + "\n").encode()
    if verify_existing and path.exists():
        if path.read_bytes() != payload:
            raise ValueError(f"Existing metadata differs: {path.name}")
        return
    publish_file(path, lambda tmp: tmp.write_bytes(payload))


def arm_checkpoint(directory, arm, binding, fit, save, load):
    """Reserve the attempt before fitting. An incomplete attempt never reruns automatically."""
    started = directory / f"{arm}.started.json"
    metadata = directory / f"{arm}.fit.json"
    checkpoint = directory / f"{arm}.joblib"
    if started.exists():
        if json.loads(started.read_bytes()) != binding:
            raise ValueError(f"Changed fit binding for {arm}")
        if not metadata.is_file() or not checkpoint.is_file():
            raise ValueError(f"Interrupted fit requires adjudication: {arm}")
        receipt = json.loads(metadata.read_bytes())
        if receipt["binding"] != binding or digest(checkpoint) != receipt["checkpoint_sha256"]:
            raise ValueError(f"Checkpoint binding or digest mismatch: {arm}")
        return load(checkpoint), receipt["timing"]
    if metadata.exists() or checkpoint.exists():
        raise ValueError(f"Orphan checkpoint without attempt record: {arm}")
    publish_json(started, binding)
    model, timing = fit()
    publish_file(checkpoint, lambda tmp: save(model, tmp))
    publish_json(metadata, {"timing": timing, "binding": binding, "checkpoint_sha256": digest(checkpoint)})
    return model, timing
