# FileSync CLI

A small Python command-line application for one-way synchronization of files and folders.

The program stores source/target pairs, compares them manually or on a configurable schedule, and copies missing or changed content from the source to the target.

## Features

- Synchronizes individual files or complete folder trees
- Compares file contents instead of relying only on timestamps
- Creates missing target folders automatically
- Stores synchronization pairs in `sync_pairs.json`
- Removes saved pairs through a numbered menu
- Supports manual synchronization and standby mode
- Displays the next scheduled run and a live countdown
- Never deletes extra files from the target folder
- Prevents identical or nested source/target folders

## Requirements

- Python 3.10 or newer
- No third-party Python packages are required

The application is primarily designed for Windows. Standby mode uses **ESC** on Windows and **Ctrl+C** on other operating systems.

## Run the application

```bash
python file_sync_cli.py
```

The program creates `sync_pairs.json` next to the script. When packaged as an executable, the file is created next to the executable.

## How synchronization works

Synchronization is **one-way**:

```text
source -> target
```

- Missing target files are copied.
- Changed target files are replaced with the source version.
- Matching files are left unchanged.
- Files that exist only in the target are not deleted.

Always test important paths with non-critical sample data first.

## Build a Windows executable

With PyInstaller:

```bash
pip install pyinstaller
pyinstaller --onefile file_sync_cli.py
```

The executable will be created in the `dist` folder.

You can also use `auto-py-to-exe` as a graphical interface for PyInstaller and select:

- **One File**
- **Console Based**

## Project files

```text
file-sync-cli/
├── file_sync_cli.py
├── README.md
├── LICENSE
├── .gitignore
└── assets/
    ├── filesync-icon.png
    └── filesync-icon.ico
```

## Limitations

- The automatic interval and last-run time are not persisted after closing the program.
- Files currently in use may be locked by the operating system and cannot always be replaced.
- The project does not provide bidirectional conflict resolution.

## License

This project is licensed under the MIT License.
