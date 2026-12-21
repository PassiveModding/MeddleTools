import os
import zipfile
from os import path

ARCHIVE_EXTENSION = ".meddle"
MODEL_EXTENSIONS = (".gltf", ".glb")


def is_meddle_archive(filepath: str) -> bool:
    return filepath.lower().endswith(ARCHIVE_EXTENSION)


def extract_meddle_archive(archive_path: str) -> list[str]:
    """Extracts a .meddle file (a renamed zip) next to itself and returns the model files inside.

    Textures are loaded from disk by path instead of packed, so the folder has to outlive the session.
    Existing files in the target folder are overwritten.
    """
    archive_path = path.abspath(archive_path)
    target = path.splitext(archive_path)[0]
    target_root = path.normcase(path.abspath(target)) + os.sep

    with zipfile.ZipFile(archive_path) as archive:
        for member in archive.infolist():
            destination = path.normcase(path.abspath(path.join(target, member.filename)))
            if not destination.startswith(target_root):
                raise ValueError(f"Unsafe path in archive: {member.filename}")
        archive.extractall(target)

    return find_model_files(target)


def find_model_files(root: str) -> list[str]:
    models = [path.join(root, name) for name in sorted(os.listdir(root))
              if name.lower().endswith(MODEL_EXTENSIONS) and path.isfile(path.join(root, name))]
    if models:
        return models

    # models normally sit at the root, fall back to subfolders other than the texture cache
    for folder, subfolders, names in os.walk(root):
        subfolders[:] = sorted(s for s in subfolders if s.lower() != "cache")
        found = [path.join(folder, name) for name in sorted(names) if name.lower().endswith(MODEL_EXTENSIONS)]
        if found:
            return found

    return []
