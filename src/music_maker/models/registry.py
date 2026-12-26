"""Where model weights come from, and proof that they are the expected files."""

from __future__ import annotations

import contextlib
import errno
import logging
import os
import shutil
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path

from ..config import in_client, in_container, models_dir
from ..downloads import checking, downloading, starting
from ..storage import locked, remove_tree, sha256_file

MUSCRIPTOR_REPO = "MuScriptor/muscriptor-large"
MUSCRIPTOR_PAGE = f"https://huggingface.co/{MUSCRIPTOR_REPO}"
MUSCRIPTOR_REVISION = "8809fdfbed2affa7ade94a7059e746e3880720e7"
# The same files, for those without access on Hugging Face: a zip on the authors' Google Drive.
MUSCRIPTOR_DRIVE_ID = "1AgZILwBisIuT3yFtfxyVdxNKzVqxvl2S"
# Config first, weights last (see download_muscriptor).
MUSCRIPTOR_FILES = {
    "config.json": "16bedd02b18770e43740419b0d5777f231047e96e8987f498e8a1123c39c9852",
    "model.safetensors": "ac4eb6ea87dfc26b6ca6b954c6b967ab87ad4c7d08e078b25214f13ed051f397",
}
# The lighter size of the same model. On Google Drive there is only the large one.
MEDIUM_REPO = "MuScriptor/muscriptor-medium"
MEDIUM_PAGE = f"https://huggingface.co/{MEDIUM_REPO}"
MEDIUM_REVISION = "f32236969308476e01fd3aae67357de5feb05a2d"
MEDIUM_SHA256 = "ac80adbdf85d87231735fd948af7013441c0afced316c4e9067fd5d8a7fb97ec"
# Written at the first start of the installed program, by the answer about the main model.
MAIN_MODEL_SKIPPED = "main-model-skipped"
MAIN_MODEL_ACCEPTED = "main-model-accepted"
CRNN_REPO = "xavriley/midi-transcription-models"
CRNN_REVISION = "b7bec65a2b860aca72856b0feef58b5df407b777"


class ModelRefused(Exception):
    """A weight file is not the one this project was tested with."""


class NoAccess(ModelRefused):
    """The model asked for cannot be had. The message says what to do."""


class WrongCopy(ModelRefused):
    """What was downloaded is not the expected model: going on from there would be of no use."""


@dataclass(frozen=True)
class Weights:
    """A checkpoint fetched by audio-separator, with every file it consists of."""

    filename: str
    files: dict[str, str]  # name -> SHA-256


SIX_STEMS = Weights(
    "BS-Roformer-SW.ckpt",
    {
        "BS-Roformer-SW.ckpt": "24e7d35ee9c64415673d3fd33e06a67cac2c103c5df6267ba1576459c775916e",
        "BS-Roformer-SW.yaml": "b558996f1e25eb48798bd6502505a5de94c4f966d6edfb1a0420f06cc40b501a",
    },
)
LEAD_BACKING = Weights(
    "bs_roformer_karaoke_frazer_becruily.ckpt",
    {
        "bs_roformer_karaoke_frazer_becruily.ckpt": "eb90ee24c1154d83fbcfd27e96182f19e061557cc6e4746953125e08c29389f9",
        "config_bs_roformer_karaoke_frazer_becruily.yaml": "1d3b58b473025183d0d3c91e7a444cb5f1418d9f34e8f46b8d2fb10d2cc8ab34",
    },
)
DRUM_PIECES = Weights(
    "MDX23C-DrumSep-aufr33-jarredou.ckpt",
    {
        "MDX23C-DrumSep-aufr33-jarredou.ckpt": "d2a4aa53eb584d21eead358a4e66d1882ad182911be018f052b5da73be9096d0",
        "config_drumsep_mdx23c.yaml": "17d1649a227f841165bdb4c11a42082898192a1ea3ceab7e7e0b9293d6589dd6",
    },
)
WINDS = Weights(
    "17_HP-Wind_Inst-UVR.pth",
    {"17_HP-Wind_Inst-UVR.pth": "acc6d472b4b478da9c9ab5af45b167749e05a7f65b30c7d5988b3700a513aeee"},
)
SEPARATION = (SIX_STEMS, LEAD_BACKING, DRUM_PIECES, WINDS)

BEAT_THIS_URL = "https://cloud.cp.jku.at/public.php/dav/files/7ik4RrBKTS273gp/final0.ckpt"
BEAT_THIS = Weights(
    "beat_this-final0.ckpt",
    {"beat_this-final0.ckpt": "8c328b45f59d8dd3dff219253ff6a8d6482be57d0133a29140e2febbf8eb8331"},
)


def verify(weights: Weights) -> Path:
    """Return the checkpoint path, refusing any file with unexpected content."""
    for name, expected in weights.files.items():
        path = models_dir() / name
        if not path.exists():
            raise ModelRefused(f"{path} is missing: its download did not finish. Try again.")
        if sha256_file(path) != expected:
            raise ModelRefused(
                f"{path} does not match its expected SHA-256 and was not loaded. "
                "Delete it and try again: what is missing is downloaded."
            )
    return models_dir() / weights.filename


def advice(error: Exception) -> str:
    """What to do about a download that failed."""
    if getattr(error, "errno", None) == errno.ENOSPC:
        return "The disk is full: free some space, then try again."
    return "Check the internet connection and try again: it goes on from there."


def ensure(weights: Weights) -> Path:
    """Download what is missing, then verify everything before it is loaded."""
    if any(not (models_dir() / name).exists() for name in weights.files):
        models_dir().mkdir(parents=True, exist_ok=True)
        with downloading(weights.filename):
            _download(weights)
    return verify(weights)


def _download(weights: Weights) -> None:
    if weights is BEAT_THIS:
        import torch

        torch.hub.download_url_to_file(BEAT_THIS_URL, str(models_dir() / weights.filename))
    else:
        from audio_separator.separator import Separator

        Separator(
            log_level=logging.WARNING, model_file_dir=str(models_dir()), info_only=True
        ).download_model_files(weights.filename)


def hub_file(repo: str, filename: str, revision: str) -> Path:
    """A pinned Hugging Face file, from the local cache when it is there."""
    from huggingface_hub import hf_hub_download
    from huggingface_hub.errors import LocalEntryNotFoundError

    try:
        return Path(hf_hub_download(repo, filename, revision=revision, local_files_only=True))
    except LocalEntryNotFoundError:
        with downloading(filename):
            return Path(hf_hub_download(repo, filename, revision=revision))


def muscriptor_folder() -> Path:
    """Where the copy from Google Drive goes, both files together."""
    return models_dir() / "muscriptor-large"


def _in_folder() -> bool:
    return all((muscriptor_folder() / name).exists() for name in MUSCRIPTOR_FILES)


def _in_hub_cache(repo: str = MUSCRIPTOR_REPO, revision: str = MUSCRIPTOR_REVISION) -> bool:
    from huggingface_hub import try_to_load_from_cache

    return all(isinstance(try_to_load_from_cache(repo, f, revision=revision), str) for f in MUSCRIPTOR_FILES)


def muscriptor_cached() -> bool:
    return _in_folder() or _in_hub_cache()


def _hub_access(repo: str = MUSCRIPTOR_REPO) -> tuple[bool | None, str]:
    """True or False as Hugging Face answers; None when it cannot be asked."""
    from huggingface_hub import HfApi
    from huggingface_hub.errors import GatedRepoError, HfHubHTTPError, RepositoryNotFoundError

    try:
        HfApi().auth_check(repo)
        return True, "access granted, not downloaded yet"
    except (GatedRepoError, RepositoryNotFoundError):
        return False, "access not granted"
    except (HfHubHTTPError, OSError) as e:
        return None, f"could not check access ({type(e).__name__})"


def muscriptor_access() -> tuple[bool, str]:
    """Whether MuScriptor can be used here, and why not."""
    if muscriptor_cached():
        return True, "downloaded"
    usable, reason = _hub_access()
    if usable is not False:
        return bool(usable), reason
    if (models_dir() / MAIN_MODEL_SKIPPED).exists():
        return False, "left out at the first start"
    return True, "not downloaded yet; it will come from the authors' copy on Google Drive"


def muscriptor_weights() -> Path:
    """The weights, with config.json next to them, downloaded if needed.

    From Hugging Face for those signed in with access, otherwise from the
    authors' copy on Google Drive.
    """
    if _in_folder():
        return muscriptor_folder() / "model.safetensors"
    with downloading("MuScriptor large"):
        if _in_hub_cache() or _hub_access()[0]:
            hub_file(MUSCRIPTOR_REPO, "config.json", MUSCRIPTOR_REVISION)
            return hub_file(MUSCRIPTOR_REPO, "model.safetensors", MUSCRIPTOR_REVISION)
        return download_muscriptor()


def check_medium() -> None:
    """NoAccess unless the lighter model is here or can be downloaded. No other takes its place."""
    if _in_hub_cache(MEDIUM_REPO, MEDIUM_REVISION):
        return
    usable, reason = _hub_access(MEDIUM_REPO)
    if not usable:
        sign_in = "make docker-login" if in_container() else "uv run hf auth login"
        raise NoAccess(
            f"The lighter model is not on this computer: {reason}. Accept its terms at {MEDIUM_PAGE}, sign in "
            f"with `{sign_in}`, then try again. Or go on with the large model."
        )


def medium_weights() -> Path:
    """The weights of the lighter model, with config.json next to them, downloaded if needed."""
    check_medium()
    hub_file(MEDIUM_REPO, "config.json", MEDIUM_REVISION)
    path = hub_file(MEDIUM_REPO, "model.safetensors", MEDIUM_REVISION)
    if sha256_file(path) != MEDIUM_SHA256:
        raise ModelRefused(
            f"{path} does not match its expected SHA-256 and was not loaded. Delete it and try again."
        )
    return path


def download_muscriptor() -> Path:
    """Download the zip from Google Drive and keep its two files only if they are the expected ones.

    An interrupted download stays, and the next one goes on from there. So there is one at a time:
    two runs that need the model for the first time would write into the same file.
    """
    folder = models_dir() / "download"
    starting()
    with locked(folder / "lock", wait=True):
        if not _in_folder():
            try:
                _from_drive(folder / "muscriptor.zip", folder / "files")
            except WrongCopy:
                for path in folder.glob("muscriptor.zip*"):
                    path.unlink()
                remove_tree(folder / "files")
                raise
    # Another run may be waiting at the lock: it finds the model, and the folder is its to remove.
    shutil.rmtree(folder, ignore_errors=True)
    return muscriptor_folder() / "model.safetensors"


def _from_drive(archive: Path, unpacked: Path) -> None:
    import gdown

    try:
        gdown.download(id=MUSCRIPTOR_DRIVE_ID, output=str(archive), use_cookies=False, resume=True)
    except Exception as e:  # gdown has its own errors, and those of requests
        problem = f"MuScriptor could not be downloaded from Google Drive ({type(e).__name__})."
        other = "" if in_client() else " Or use --fallback."
        raise ModelRefused(f"{problem} {advice(e)}{other}") from e
    if not archive.exists():
        raise ModelRefused("MuScriptor could not be downloaded from Google Drive. Try again later.")
    checking()
    remove_tree(unpacked)  # of a time when unpacking was interrupted
    unpacked.mkdir()
    try:
        with zipfile.ZipFile(archive) as z:
            for entry in z.infolist():
                # Only the expected names, wherever they are in the zip; nothing else is written.
                name = Path(entry.filename).name
                if name in MUSCRIPTOR_FILES and not entry.is_dir() and not (unpacked / name).exists():
                    with z.open(entry) as source, (unpacked / name).open("wb") as target:
                        shutil.copyfileobj(source, target, 1 << 20)
    except (zipfile.BadZipFile, zlib.error, EOFError) as e:
        raise WrongCopy("The Google Drive copy of MuScriptor arrived damaged. Try again.") from e
    for name, expected in MUSCRIPTOR_FILES.items():
        if not (unpacked / name).exists():
            raise WrongCopy(f"The Google Drive copy of MuScriptor has no {name}.")
        if sha256_file(unpacked / name) != expected:
            raise WrongCopy(f"The Google Drive copy of MuScriptor has a different {name} and was not kept.")
    archive.unlink()
    muscriptor_folder().mkdir(exist_ok=True)
    for name in MUSCRIPTOR_FILES:  # the weights last: once they are there, both are
        os.replace(unpacked / name, muscriptor_folder() / name)


@contextlib.contextmanager
def safe_torch_load():
    """Force weights-only loading in libraries that ask for full unpickling.

    Some checkpoints hold NumPy arrays. Rebuilding an array runs no code from the
    file, so those few functions are allowed.
    """
    import numpy as np
    import torch

    original = torch.load
    allowed = [
        (np._core.multiarray._reconstruct, "numpy.core.multiarray._reconstruct"),
        (np._core.multiarray.scalar, "numpy.core.multiarray.scalar"),
        np.ndarray,
        np.dtype,
        *{type(np.dtype(kind)) for kind in ("f4", "f8", "i4", "i8", "?")},
    ]

    def load(*args, **kwargs):
        return original(*args, **{**kwargs, "weights_only": True})

    torch.load = load
    try:
        with torch.serialization.safe_globals(allowed):
            yield
    finally:
        torch.load = original


def free_gpu() -> None:
    import gc

    import torch

    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    elif torch.backends.mps.is_available():
        torch.mps.empty_cache()


# The share of the memory the system recommends for the graphics of a Mac, which is part of the
# computer's own: PyTorch would take 1.7 times that, and the computer stops answering long before.
# The second is where it starts giving back what it keeps for later.
MAC_LIMITS = {"PYTORCH_MPS_HIGH_WATERMARK_RATIO": "1.0", "PYTORCH_MPS_LOW_WATERMARK_RATIO": "0.9"}


def device() -> str:
    """Where the large models run: "cuda", "mps" (the graphics of a Mac) or "cpu"."""
    import torch

    if os.environ.get("MUSIC_MAKER_DEVICE") == "cpu":
        return "cpu"
    if torch.cuda.is_available():
        return "cuda"
    if not torch.backends.mps.is_available():
        return "cpu"
    if not MAC_LIMITS.keys() & os.environ.keys():  # read by PyTorch when it first uses the graphics
        os.environ.update(MAC_LIMITS)
    return "mps"


def light_device() -> str:
    """Where the small models run. On a Mac they take seconds on the processor, one of them knows
    nothing else, and the memory of the graphics is better left to the large ones."""
    found = device()
    return "cpu" if found == "mps" else found


def lent_memory() -> int | None:
    """Bytes the graphics card has, or that a Mac lends to its graphics; None on the processor."""
    import torch

    match device():
        case "cuda":
            return torch.cuda.get_device_properties(0).total_memory
        case "mps":
            return torch.mps.recommended_max_memory()
    return None
