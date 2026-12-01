import os
import sys
import time
import asyncio
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional, Union

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_TARGET_DIRS = [
    BACKEND_DIR / "data" / "uploads",
    BACKEND_DIR / "data" / "stems",
]

# Preserve these files from automated cleanup
PROTECTED_FILENAMES = {".gitkeep", ".gitignore", "dummy.mp3", "dummy.mp4"}


def cleanup_old_files(
    directories: Optional[List[Union[str, Path]]] = None,
    max_age_seconds: int = 3600
) -> Dict[str, Any]:
    """
    Deletes files from specified directories that are older than max_age_seconds (default: 1 hour).

    Args:
        directories: List of directories to clean (defaults to uploads and stems).
        max_age_seconds: Age in seconds after which a file is considered expired (3600 = 1 hour).

    Returns:
        Dict[str, Any]: Summary containing deleted count, files, and any errors encountered.
    """
    if directories is None:
        target_dirs = DEFAULT_TARGET_DIRS
    else:
        target_dirs = [Path(d).resolve() for d in directories]

    now = time.time()
    deleted_files: List[str] = []
    errors: List[str] = []

    for directory in target_dirs:
        if not directory.exists() or not directory.is_dir():
            continue

        try:
            for item in directory.iterdir():
                if item.is_file():
                    # Skip protected files
                    if item.name in PROTECTED_FILENAMES:
                        continue

                    try:
                        file_mtime = item.stat().st_mtime
                        age_seconds = now - file_mtime

                        if age_seconds > max_age_seconds:
                            item.unlink()
                            deleted_files.append(str(item))
                            logger.info(f"Cleanup: Deleted expired file {item.name} (Age: {int(age_seconds)}s)")
                    except Exception as file_err:
                        err_msg = f"Failed to delete {item.name}: {file_err}"
                        errors.append(err_msg)
                        logger.warning(err_msg)
        except Exception as dir_err:
            err_msg = f"Error reading directory {directory}: {dir_err}"
            errors.append(err_msg)
            logger.warning(err_msg)

    return {
        "status": "success",
        "deleted_count": len(deleted_files),
        "deleted_files": deleted_files,
        "errors": errors,
        "max_age_seconds": max_age_seconds
    }


async def periodic_cleanup_loop(
    interval_seconds: int = 1800,
    max_age_seconds: int = 3600
):
    """
    Background asynchronous loop that runs cleanup_old_files periodically.
    (Default: runs every 30 minutes, removing files older than 1 hour).
    """
    logger.info(f"Starting periodic cleanup task (Interval: {interval_seconds}s, Max Age: {max_age_seconds}s)")
    while True:
        try:
            await asyncio.to_thread(cleanup_old_files, None, max_age_seconds)
        except Exception as e:
            logger.error(f"Error in periodic cleanup task: {e}")
        await asyncio.sleep(interval_seconds)


if __name__ == "__main__":
    age = int(sys.argv[1]) if len(sys.argv) > 1 else 3600
    print(f"Running file cleanup for files older than {age} seconds...")
    summary = cleanup_old_files(max_age_seconds=age)
    print(f"Cleaned up {summary['deleted_count']} files.")
    if summary["deleted_files"]:
        for f in summary["deleted_files"]:
            print(f"  Removed: {f}")
    if summary["errors"]:
        print("Errors:")
        for e in summary["errors"]:
            print(f"  {e}")

