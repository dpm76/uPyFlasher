# flash
Manages the flash storage of a MCU with Micropython.

## Usage
`flash [-h] [-b] [-d DEVICE] [-e] [-l NUMBER] [-m FUNCTION] [-n] [-p REMOTE_PATH] [-v] [--version] [LOCAL_PATH]`

### Positional arguments:
`LOCAL_PATH`

Application root path. All files and directories within this path will be flashed.

### Optional arguments:
`-h, --help`

show this help message and exit

`-b, --binary`

Forces all files to be copied in binary mode.

`-d DEVICE, --device DEVICE`

(default='/dev/ttyUSB0') The serial terminal or IP address where the MCU is attached to.

`-e, --erase`

Erases all user's Python code.

`-l NUMBER, --lines NUMBER`

(default=5) Flushes text files after NUMBER lines. Ignored for binary files.
  
`-m FUNCTION, --main FUNCTION`

The passed function will be executed on start or reset, usualy the 'main' function. The Python's module notation is used, i.e.
myapp.mymodule.myentrypoint. This function can not have any argument.
  
`-n, --nomain`
  
Clear the entry point (main function) but sets path. Therefore the device executes no action after start or reset.

`-p REMOTE_PATH, --remotepath REMOTE_PATH`

The code will be copied into the given path.

`-v, --verbose`

Show more information about the flashing process.

`--version`

show program's version number and exit

## Running Tests

Unit tests use Python's built-in `unittest` module with mocked `Pyboard` connections (no physical MicroPython board required):

```bash
python3 -m unittest discover -s tests -v
```
