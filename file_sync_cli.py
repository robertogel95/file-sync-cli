"""FileSync CLI.

A small one-way file and folder synchronization tool.

The application stores source/target pairs in a JSON file, compares them on
request or at a configurable interval, and copies missing or changed content
from the source to the target. Extra files in the target are never deleted.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import filecmp
import json
from pathlib import Path
import shutil
import sys
import time
from typing import Final

try:
    import msvcrt  # Windows-only keyboard input without pressing Enter.
except ImportError:  # Allows the script to run on non-Windows systems.
    msvcrt = None


APP_NAME: Final = "FileSync CLI"
DEFAULT_INTERVAL_DAYS: Final = 7
ESCAPE_KEY: Final = b"\x1b"


def get_program_directory() -> Path:
    """Return the directory of the executable or Python script."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


DATA_FILE: Final = get_program_directory() / "sync_pairs.json"

sync_pairs: dict[str, str] = {}
last_run: datetime | None = None
sync_interval = timedelta(days=DEFAULT_INTERVAL_DAYS)


def clean_path_input(value: str) -> str:
    """Remove surrounding spaces and quotation marks from pasted paths."""
    return value.strip().strip('"')


def load_sync_pairs() -> dict[str, str]:
    """Load saved synchronization pairs from the JSON data file."""
    if not DATA_FILE.exists():
        return {}

    try:
        with DATA_FILE.open("r", encoding="utf-8") as file:
            loaded_data = json.load(file)

        if not isinstance(loaded_data, dict):
            print("ERROR: The data file does not contain a valid object.")
            return {}

        if not all(
            isinstance(source, str) and isinstance(target, str)
            for source, target in loaded_data.items()
        ):
            print("ERROR: The data file contains invalid synchronization pairs.")
            return {}

        return loaded_data

    except json.JSONDecodeError:
        print("ERROR: The JSON data file is damaged or invalid.")
        return {}
    except OSError as error:
        print("ERROR: Synchronization pairs could not be loaded.")
        print(error)
        return {}


def save_sync_pairs() -> None:
    """Save synchronization pairs to JSON using an atomic file replacement."""
    temporary_file = DATA_FILE.with_suffix(".tmp")

    try:
        with temporary_file.open("w", encoding="utf-8") as file:
            json.dump(sync_pairs, file, indent=4, ensure_ascii=False)

        temporary_file.replace(DATA_FILE)

    except OSError as error:
        print("ERROR: Synchronization pairs could not be saved.")
        print(error)

        try:
            temporary_file.unlink(missing_ok=True)
        except OSError:
            pass


def paths_overlap(path_one: str, path_two: str) -> bool:
    """Return True when two paths are identical or one contains the other."""
    first = Path(path_one).resolve(strict=False)
    second = Path(path_two).resolve(strict=False)

    if first == second:
        return True

    try:
        first.relative_to(second)
        return True
    except ValueError:
        pass

    try:
        second.relative_to(first)
        return True
    except ValueError:
        return False


def add_sync_pair() -> None:
    """Add or update a source/target synchronization pair."""
    source = clean_path_input(
        input("Enter the full path to the source file or folder: ")
    )
    target = clean_path_input(
        input("Enter the full path to the target file or folder: ")
    )

    if not source or not target:
        print("ERROR: Source and target paths must not be empty.")
        return

    source_path = Path(source)
    target_path = Path(target)

    if not source_path.exists():
        print("ERROR: The source path does not exist or is not reachable:")
        print(source)
        return

    if source_path.resolve(strict=False) == target_path.resolve(strict=False):
        print("ERROR: Source and target paths must not be identical.")
        return

    if source_path.is_dir() and paths_overlap(source, target):
        print("ERROR: Source and target folders must not contain each other.")
        return

    if source in sync_pairs:
        print("A synchronization pair already exists for this source path.")
        overwrite = input("Replace its target path? (y/n): ").strip().lower()

        if overwrite != "y":
            print("Operation cancelled.")
            return

    sync_pairs[source] = target
    save_sync_pairs()
    print("Synchronization pair saved successfully.")


def remove_sync_pair() -> None:
    """Remove a synchronization pair by its displayed number."""
    if not sync_pairs:
        print("No synchronization pairs are currently saved.")
        return

    show_sync_pairs()
    choice = input("Enter the number of the pair to remove: ").strip()

    if not choice.isdigit():
        print("ERROR: Please enter a valid number.")
        return

    index = int(choice)

    if index < 1 or index > len(sync_pairs):
        print("ERROR: No synchronization pair exists under that number.")
        return

    source = list(sync_pairs.keys())[index - 1]
    target = sync_pairs[source]

    print("\nThe following synchronization pair will be removed:")
    print(f"Source: {source}")
    print(f"Target: {target}")

    confirmation = input("Remove this pair? (y/n): ").strip().lower()

    if confirmation != "y":
        print("Removal cancelled.")
        return

    sync_pairs.pop(source)
    save_sync_pairs()
    print("Synchronization pair removed successfully.")


def show_sync_pairs() -> None:
    """Display all saved synchronization pairs in a readable list."""
    if not sync_pairs:
        print("No synchronization pairs are currently saved.")
        return

    print("\nSaved synchronization pairs:\n")

    for number, (source, target) in enumerate(sync_pairs.items(), start=1):
        print(f"{number}. Source: {source}")
        print(f"   Target: {target}")
        print()


def sync_file(source: Path, target: Path) -> None:
    """Copy a source file when the target is missing or different."""
    if not source.is_file():
        print("ERROR: The source file does not exist or is not reachable.")
        return

    if target.exists() and not target.is_file():
        print("ERROR: The source is a file, but the target is a folder.")
        return

    try:
        target.parent.mkdir(parents=True, exist_ok=True)

        if target.exists() and filecmp.cmp(source, target, shallow=False):
            print("Files are already identical.")
            return

        shutil.copy2(source, target)
        print("File created or updated successfully:")
        print(target)

    except OSError as error:
        print("ERROR: The file could not be copied.")
        print("The path may be unavailable, the file may be locked, or permissions may be missing.")
        print(error)


def sync_directory(source: Path, target: Path) -> None:
    """Synchronize a folder recursively without deleting extra target files."""
    if target.exists() and not target.is_dir():
        print("ERROR: The source is a folder, but the target is a file.")
        return

    if paths_overlap(str(source), str(target)):
        print("ERROR: Source and target folders must not be identical or nested.")
        return

    new_files = 0
    updated_files = 0
    identical_files = 0
    errors = 0

    try:
        target.mkdir(parents=True, exist_ok=True)

        for source_item in source.rglob("*"):
            relative_path = source_item.relative_to(source)
            target_item = target / relative_path

            if source_item.is_dir():
                target_item.mkdir(parents=True, exist_ok=True)
                continue

            if not source_item.is_file():
                continue

            try:
                target_item.parent.mkdir(parents=True, exist_ok=True)

                if not target_item.exists():
                    shutil.copy2(source_item, target_item)
                    new_files += 1
                    print(f"New file copied: {target_item}")
                    continue

                if not target_item.is_file():
                    print(f"ERROR: A folder exists where a file is expected: {target_item}")
                    errors += 1
                    continue

                if filecmp.cmp(source_item, target_item, shallow=False):
                    identical_files += 1
                    continue

                shutil.copy2(source_item, target_item)
                updated_files += 1
                print(f"Changed file updated: {target_item}")

            except OSError as error:
                errors += 1
                print(f"ERROR: Could not synchronize {source_item}")
                print(error)

        print("\nFolder synchronization completed:")
        print(target)
        print(f"New files:       {new_files}")
        print(f"Updated files:   {updated_files}")
        print(f"Identical files: {identical_files}")
        print(f"Errors:          {errors}")
        print("Safety note: Extra files in the target folder are not deleted.")

    except OSError as error:
        print("ERROR: Folder synchronization could not be completed.")
        print("The path may be unavailable or permissions may be missing.")
        print(error)


def run_sync() -> None:
    """Run all saved synchronization pairs and update the last-run time."""
    global last_run

    if not sync_pairs:
        print("No synchronization pairs are currently saved.")
        last_run = datetime.now()
        return

    for source_value, target_value in sync_pairs.items():
        source = Path(source_value)
        target = Path(target_value)

        print("\nStarting synchronization:")
        print(f"Source: {source}")
        print(f"Target: {target}")

        if not source.exists():
            print("ERROR: The source path does not exist or is not reachable.")
            continue

        if source.is_file():
            sync_file(source, target)
        elif source.is_dir():
            sync_directory(source, target)
        else:
            print("ERROR: The source path is neither a regular file nor a folder.")

    last_run = datetime.now()
    print(f"\nSynchronization run finished at {last_run:%Y-%m-%d %H:%M:%S}.")


def run_interval_check() -> None:
    """Run synchronization when the configured interval has elapsed."""
    if last_run is None or datetime.now() - last_run >= sync_interval:
        run_sync()


def change_interval() -> None:
    """Change the automatic synchronization interval in whole days."""
    global sync_interval

    value = input("Enter the synchronization interval in days: ").strip()

    if not value.isdigit():
        print("ERROR: Please enter a positive whole number.")
        return

    days = int(value)

    if days < 1:
        print("ERROR: The interval must be at least one day.")
        return

    sync_interval = timedelta(days=days)
    print(f"Synchronization interval changed to {days} day(s).")


def get_remaining_time() -> timedelta:
    """Return the time remaining until the next automatic run."""
    if last_run is None:
        return timedelta(seconds=0)

    remaining = (last_run + sync_interval) - datetime.now()
    return max(remaining, timedelta(seconds=0))


def get_next_run_time() -> datetime:
    """Return the scheduled time of the next automatic run."""
    if last_run is None:
        return datetime.now()
    return last_run + sync_interval


def format_remaining_time(remaining: timedelta) -> str:
    """Format a timedelta as days and HH:MM:SS."""
    total_seconds = int(remaining.total_seconds())
    days = total_seconds // 86_400
    hours = (total_seconds % 86_400) // 3_600
    minutes = (total_seconds % 3_600) // 60
    seconds = total_seconds % 60
    return f"{days} day(s), {hours:02d}:{minutes:02d}:{seconds:02d}"


def standby_mode() -> None:
    """Keep checking the interval until the user exits standby mode."""
    print("\nStandby mode is active.")

    if msvcrt is not None:
        print("Press ESC to return to the main menu.\n")
    else:
        print("Press Ctrl+C to return to the main menu.\n")

    try:
        while True:
            run_interval_check()

            next_run = get_next_run_time().strftime("%Y-%m-%d %H:%M:%S")
            remaining = format_remaining_time(get_remaining_time())

            print(
                f"\rNext run: {next_run} | Remaining: {remaining}   ",
                end="",
                flush=True,
            )

            if msvcrt is not None and msvcrt.kbhit():
                if msvcrt.getch() == ESCAPE_KEY:
                    print()
                    return

            time.sleep(1)

    except KeyboardInterrupt:
        print()


MENU = f"""
==============================
{APP_NAME}
==============================

One-way synchronization for selected files and folders.
Missing or changed content is copied from source to target.
Extra files in the target are never deleted.

1 - Add synchronization pair
2 - Remove synchronization pair
3 - Show synchronization pairs
4 - Change synchronization interval
5 - Run synchronization now
6 - Start standby mode
0 - Exit
"""


def main() -> None:
    """Start the interactive console menu."""
    global sync_pairs
    sync_pairs = load_sync_pairs()

    while True:
        print(MENU)
        choice = input("Selection: ").strip()

        if not choice.isdigit():
            print("ERROR: Please enter a number from 0 to 6.")
            continue

        selection = int(choice)

        if selection == 0:
            print("Goodbye.")
            return
        if selection == 1:
            add_sync_pair()
        elif selection == 2:
            remove_sync_pair()
        elif selection == 3:
            show_sync_pairs()
        elif selection == 4:
            change_interval()
        elif selection == 5:
            run_sync()
        elif selection == 6:
            standby_mode()
        else:
            print("ERROR: Please enter a number from 0 to 6.")


if __name__ == "__main__":
    main()
