# appzip
Bundle your python application as a cross-platform executable zip app.

`appzip` can bundle your python files, non-code files, and a list of dependencies to install into a single `.pyz` file.
This file can then be run on any system (Windows, Mac, Linux) with a pre-existing Python distribution.
As installing a specific version of Python is only getting easier for end users, 
all that is needed to distribute your app is to give instructions on installing Python along with the `.pyz` file.

All dependencies will be installed on the user's system with no elevated privileges needed. 
If installing from an index like PyPI, this also ensures that no software licenses are being violated.

As the `.pyz` file is just a ZIP file, anti-virus software can easily inspect it and your users won't have to worry about false alarms.

## Installation
`appzip` can be installed via `uv` or `pip`:
```shell
uv pip install appzip
```
```shell
pip install appzip
```

## Usage
### Command Line Interface
`appzip` can be used from the command line. Run the following command to see the help page:
```shell
appzip --help
```
#### Optional Arguments
##### path
The file path to the configuration file or the folder containing a configuration file.
If the path is a folder, it will be searched for files with the following names in order:
- `appzip.toml`
- `pyproject.toml`
If not given, `path` defaults to the current working directory (`.`).

If you choose to keep your application packaging information in your `pyproject.toml` file,
running the `appzip` command from your project directory is sufficient to package your project.

##### -l/--log <LEVEL>
Filter which logs are shown in the console.
Log levels:
- `DEBUG`
- `INFO`
- `WARNING`
- `ERROR`
- `CRITICAL`
Log levels can be specified case-insensitively.
The default level is `WARNING` unless the environment variable "DEBUG" is set, in which case the default level is `DEBUG`.

Additionally, the environment variables "APPZIP_LOGLEVEL", "LOGLEVEL", or "LOG_LEVEL" in descending priority override this default.
Specifying the log level in the command directly always takes precedence.

##### -v/--version
Show the version number and exit.

##### -h/--help
Show the help page and exit.

### Python API
`appzip` also provides a Python interface.
```python
from appzip import run
from pathlib import Path

run(Path("~\projects\dummy"))
```
The `run` function takes an optional `Path` object specifying the path to the configuration file or the folder containing the configuration file.
If no arguments are given, the current working directory is searched for a file matching either `appzip.toml` or `pyproject.toml`, in that order.

## Configuration File Format
The configuration file is where you tell `appzip` how to actually package your project.
The file should be a valid TOML document and follow the basic structure of `pyproject.toml`.
The following sections explain the valid tables.
Any unknown keys or tables are ignored.
All keys are optional, but at least one entry point must be specified or the base directory must contain either `__main__.py` or `__main__.pyw`.

### `[project]`
The entries in this table follow those of the `pyproject.toml` format, enabling usage of that file as a configuration file.
- `name`: Name of the app. Defaults to the name of the app's base directory.
- `version`: Version of the app. Can be overridden in `[tool.appzip]`. Defaults to the empty string.
- `description`: Short description of the app. Defaults to the empty string.
- `requires-python`: Minimum Python version required to run the app. Defaults to the currently running Python version.
- `dependencies`: Dependencies to install. Defaults to an empty list.
- `scripts`: Console entry points to install. Defaults to an empty list.
- `gui-scripts`: Windowed console entry points to install. Defaults to an empty list.

### `[project.entry-points."appzip.ep.console"]`
### `[project.entry-points."appzip.ep.console.w"]`
Entry points specified in this group will override any found in `[project.scripts]` or `[project.gui-scripts]`.
Entry points in the group ending in `.w` will be windowed (like `[project.gui-scripts]`).
If the `:` character is found within the entry point's value, it will be parsed according to the entry point specification.
Otherwise, it will be interpreted as a path relative to the base directory of the application.
Paths will be run as python scripts with the base directory as the working directory.
Folders can be run as long as they contain a file named `__main__.py`.
If no entry points are specified in the `[project]` table at all, the base directory will be searched for a `__main__.py` or `__main__.pyw` file.
If neither are found, `appzip` will exit with an error.

### `[dependency-groups]`
If a key called `"appzip"` exists within this table, its value should be a list of strings.
The strings will be interpreted as dependency specifiers and will be installed along with the dependencies specified in `[project]`.

### `[tool.appzip]`
- `version`: Version of the app. Defaults to the empty string.
- `base_dir`: Path to the base directory of the application. Defaults to the current working directory.
- `build_dir`: Path to the build directory, where logs and build artifacts are placed.
Defaults to `"build"`. Relative paths are relative to the base directory.
- `dist_dir`: Path to the dist directory, where the final ZIP file is placed.
Defaults to `"dist"`. Relative paths are relative to the base directory.
- `include`: A list of string patterns for `Path.glob(pattern, recurse_symlinks=True)`.
All matching files will be included unless excluded. Defaults to `["**/*"]`.
- `exclude`: A list of string patterns for `Path.glob(pattern, recurse_symlinks=True)`.
All matching files will be excluded. Defaults to `["build", "dist"]`.

## Why `appzip`?
`appzip` was mostly inspired by [pyempaq](https://github.com/facundobatista/pyempaq), 
which introduced me to the concept of creating cross-platform executable zip files.
However, while `pyempaq` is an executor that caches its installations (the app mainly lives in the ZIP file), 
`appzip` is an installer ONLY (the ZIP file can be thrown away after installing).

Here are some of the major differences between `appzip` and `pyempaq`:
APPZIP / PYEMPAQ
- TOML / YAML
- can read from `pyproject.toml` directly / requires a separate configuration file
- uses the modern entry point specification / uses a custom format
- preserves symbolic links when installing / doesn't install symlinks correctly
- can overwrite existing installations / installs them alongside
- supports multiple console entry points / only one entry point per ZIP file

## Contributing
`appzip` was developed mainly for personal use and in an effort to further my skills as a developer.
As such, I would prefer that all contributions to this repository remain my own.
With that being said, I licensed `appzip` permissively (MIT!), so feel free to fork and modify as you please!
