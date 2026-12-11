"""PNG I/O through Python paths, including Windows project names with non-ASCII characters."""
import os
import tempfile

import cv2
import numpy as np


def read_png(path):
    try:
        with open(path, 'rb') as source:
            data = source.read()
    except FileNotFoundError:
        return None
    if not data:
        return None
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)


def write_png(path, image, params=()):
    """Publish a complete PNG so a render and a reader can share the directory."""
    ok, data = cv2.imencode('.png', image, params)
    if not ok:
        raise OSError(f'could not encode PNG: {path}')
    directory = os.path.dirname(os.path.abspath(path))
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=directory, suffix='.tmp', delete=False) as target:
            temporary = target.name
            target.write(memoryview(data))
        os.replace(temporary, path)
    except OSError as error:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass
        raise OSError(f'could not write {path}: {error.strerror or error}') from error
