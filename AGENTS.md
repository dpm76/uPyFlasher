# AGENTS.md

Guidelines for AI coding agents working on **uPyFlasher** (`flash.py`), a CLI tool for managing flash storage and deploying MicroPython applications onto MicroPython-enabled microcontrollers.

## 1. Project Overview

- **Purpose**: Copy local MicroPython source files, directories, and binary assets to a target MCU running MicroPython, and manage the device's `main.py` entry point and `/flash/userapp` storage.
- **Target Platforms**: Generic MicroPython boards (ESP32, ESP8266, RP2040 / Raspberry Pi Pico, Pyboard / STM32, etc.) connected over serial (USB-UART / CDC) or network (telnet).
- **Runtime**: Host-side Python 3 (`python3`, tested with Python 3.10+).

### Repository Layout

| Path | Role | Agent Policy |
| :--- | :--- | :--- |
| `flash.py` | Main CLI tool and flashing logic | Primary source file; maintain CLI compatibility |
| `pyboard.py` | Upstream MicroPython `pyboard` interface | **Do not modify**; treat as external upstream code |
| `README.md` | CLI usage and options reference | Update whenever CLI flags or behavior change |
| `playground/` | Sample files (`binary_file.py`, `test.bin`) | Keep for manual testing; do not treat as automated tests |
| `tests/` | Unit tests (`unittest` + `unittest.mock`) | Add/update tests for every change to `flash.py` |

---

## 2. Commands & Verification

Always run verification commands after modifying `flash.py` or `tests/`:

```bash
# Run the full unit test suite (no physical board required)
python3 -m unittest discover -s tests -v

# Syntax / bytecode compilation check
python3 -m py_compile flash.py

# Verify CLI help output
python3 flash.py --help
```

### Hardware Safety Rules

- **Never** run `flash.py` against a real serial port (`/dev/ttyUSB*`, `/dev/ttyACM*`, `COM*`) or device IP without explicit user confirmation.
- **Never** trigger destructive remote operations (`--erase`, `--main`, `--nomain`, or flashing files) on a live board during automated checks.
- All automated tests **must** mock `Pyboard` (`pyboard.Pyboard`) and interactive prompts (`_prompt` / `builtins.input`).

---

## 3. Coding Conventions

- **Style**: Follow PEP 8 for all new code and edits. Use clear, intention-revealing names and keep functions small and single-purpose.
- **Upstream Isolation**: Keep `pyboard.py` completely untouched so it can be synced with upstream MicroPython without merge conflicts.
- **Error Handling**: Handle `PyboardError`, `OSError`, and invalid CLI arguments explicitly. Always close remote file handles and exit raw REPL (`pyb.exit_raw_repl()`, `pyb.close()`) inside `try ... finally` blocks.
- **CLI Compatibility**: Preserve existing flags (`-b`, `-d`, `-e`, `-l`, `-m`, `-n`, `-p`, `-v`, `--list`, `--dump_file`, `--version`) and exit/output behavior unless a breaking change is explicitly requested.
- **Documentation**: Keep `README.md` and docstrings accurate when adding or modifying options.

---

## 4. MicroPython Platform Guidelines

When writing host-side tooling or device-side Python snippets executed on a MicroPython MCU, follow these platform constraints:

### 4.1 Filesystem & Path Portability
- **Root mount differences**: Not all MicroPython ports mount flash at `/flash`. Pyboard/STM32 and WiPy use `/flash` (and `/sd`), whereas ESP32, ESP8266, and RP2040 typically mount internal flash at `/`. When generalizing path handling, avoid assuming `/flash` exists on every board without checking or allowing configuration.
- **POSIX separators**: Always normalize remote device paths to forward slashes (`/`), even when `uPyFlasher` runs on Windows.
- **No `os.path` on the MCU**: MicroPython's built-in `os` (`uos`) module does not provide `os.path` on most ports. Device-side expressions sent via `pyb.exec()` or `pyb.eval()` must use `os.stat()`, `os.listdir()`, `os.mkdir()`, `os.remove()`, `os.rmdir()`, and string operations.

### 4.2 Memory, Flash & Buffer Constraints
- **Limited RAM & slow flash**: Microcontrollers have constrained heap memory (often tens of KB to a few MB) and slow flash write/erase cycles.
- **Chunked transfers**: Transfer data in small, bounded chunks (`BINARY_BUFFER_SIZE = 64`, `DUMP_BUFFER_SIZE = 128`) and flush text writes periodically (`FLUSH_AFTER_LINES = 5`) to avoid overflowing UART/REPL buffers or causing device hangs.
- **Resource cleanup**: Always close remote files (`f.close()`) in `try ... finally` blocks; unclosed file descriptors on an MCU can exhaust available handles or corrupt flash state.

### 4.3 Raw REPL & Serial/Network Communication
- **REPL lifecycle**: Always enter raw REPL (`pyb.enter_raw_repl()`) before running remote commands and exit raw REPL (`pyb.exit_raw_repl()`) before closing the connection.
- **String escaping**: When sending line-by-line Python code over raw REPL (`f.write('...')`), carefully escape single quotes, double quotes, backslashes, `\r`, and `\n`. For binary files or non-ASCII content, use binary mode (`-b` / `flashBinaryFile`) with `bytes` literals.
- **Avoid CPython-only features on device**: Any code executed on the MCU (via `pyb.exec()`, `pyb.eval()`, or written to `main.py`) must use MicroPython-compatible syntax and standard library modules (`os`, `sys`, `utime`/`time`, `machine`, `gc`). Never emit CPython-only imports (`pathlib`, `typing`, `subprocess`, `shutil`) into device-side code.

### 4.4 Deployment Hygiene & Entry Points
- **Exclude host artifacts**: Never copy `__pycache__/`, `*.pyc`, `.git/`, IDE metadata (`.idea/`, `.vscode/`), or virtual environments to the MCU.
- **`boot.py` vs `main.py`**: Never modify `boot.py` unless explicitly required. Keep generated `main.py` minimal (setting `sys.path` and invoking the configured entry-point function) so users can easily recover a board with `--nomain` or `--erase`.
