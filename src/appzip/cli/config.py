from pathlib import Path
from annotationlib import get_annotations
from platform import python_version_tuple
from dataclasses import dataclass, replace
import os
from keyword import iskeyword

from msgspec import Struct, field, toml
from packaging.specifiers import SpecifierSet
from packaging.requirements import Requirement
from packaging.dependency_groups import DependencyGroupResolver

from .utils import Format
from .errors import *

PY_VER = python_version_tuple()

CONFIG_NAMES = (
    "appzip.toml",
    "pyproject.toml",
)


def dot_string_is_valid(string: str) -> bool:
    return all(s.isidentifier() and not iskeyword(s) for s in string.split("."))


@dataclass
class EntryPoint:
    name: str
    value: str
    group: str
    module: str = ""
    attr: str = ""

    def __post_init__(self):
        self.module, _, self.attr = self.value.partition(":")
        # Filepath entry point.
        if not self.attr:
            return
        # Function call entry point.
        if not dot_string_is_valid(self.module) or not dot_string_is_valid(self.attr):
            raise ValidationError(f"Invalid entry point: {self.value}")

    def validate_path(self, base_dir: Path):
        # Function call entry point.
        if self.attr:
            return
        # Filepath entry point.
        if not (base_dir / self.module).exists():
            raise ValidationError(f"Missing entry point: {Format.path(base_dir)}{self.value}")

    def with_group(self, group: str):
        """Return an identical ``EntryPoint`` but with ``group``."""
        return replace(self, group=group)


class EntryPoints(list):
    @classmethod
    def validate(cls, obj: dict[str, str] | dict[str, dict[str, str]]):
        eps: list[EntryPoint] = cls()
        for group, ep in obj.items():
            # Project scripts or gui scripts.
            if type(ep) is str:
                eps.append(EntryPoint(group, ep, ""))
            # Entry points table.
            if type(ep) is dict and group.startswith("appzip."):
                eps.extend(EntryPoint(n, v, group) for n, v in ep.items())  # noqa
        return eps


def validate_dir(obj: str, create: bool = False) -> Path:
    """Perform directory validation.

    If the path exists and isn't a dir, an error is raised.
    If ``create`` is ``True`` and the path doesn't exist, it will be created.
    If ``create`` is ``False`` and the path doesn't exist, an error is raised.
    """
    path = Path(obj).expanduser()
    if not path.is_absolute():
        path = BaseDirPath.base / path
    try:
        if path.exists():
            if not path.is_dir():
                raise FileExistsError
        elif create:
            path.mkdir(parents=True, exist_ok=True)
        return path.resolve(True)
    except FileExistsError:
        raise ValueError(f"'{path}' is not a directory") from None
    except OSError:
        raise ValueError(f"'{path}' does not exist or contains symlink loops") from None


class BaseDirPath(Path):
    """Type for the base dir, used for decoder hook and validation."""
    base: Path  # Global access to the base directory.

    @classmethod
    def validate(cls, obj: str):
        # Validating a new base dir changes it for all relative paths.
        cls.base = (path := validate_dir(obj))
        return cls(path)


class DirPath(Path):
    """Type for a dir, used for decoder hook and validation."""
    @classmethod
    def validate(cls, obj: str):
        return cls(validate_dir(obj, create=True))


def dec_hook(type_: type, obj):
    if type_ in (Requirement, SpecifierSet, DependencyGroupResolver):
        return type_(obj)
    if hasattr(type_, "validate") and callable(type_.validate):
        return type_.validate(obj)
    module = "" if type_.__module__ in (None, "builtins") else f"{type_.__module__}."
    raise NotImplementedError(f"unsupported type '{module}{type_.__qualname__}'")


class Base(Struct, frozen=True, rename="kebab"):
    """Base struct holding common settings."""
    pass


class Project(Base, frozen=True):
    name: str = field(default_factory=lambda: BaseDirPath.base.name)
    version: str = ""
    description: str = ""
    requires_python: SpecifierSet = SpecifierSet(f">={PY_VER[0]}.{PY_VER[1]}")
    dependencies: list[Requirement] = []
    scripts: EntryPoints = EntryPoints()
    gui_scripts: EntryPoints = EntryPoints()
    entry_points: EntryPoints = EntryPoints()


class Appzip(Base, frozen=True):
    version: str | None = None
    base_dir: BaseDirPath = field(default_factory=lambda: BaseDirPath.validate("."))
    build_dir: DirPath = field(default_factory=lambda: DirPath.validate("build"))
    dist_dir: DirPath = field(default_factory=lambda: DirPath.validate("dist"))
    include: tuple[str, ...] = ("**/*",)
    exclude: tuple[str, ...] = ("build", "dist")


class Tool(Base, frozen=True):
    appzip: Appzip = field(default_factory=Appzip)


class ConfigFile(Base, frozen=True):
    """Represents the entire configuration file."""
    # Any table with a default that relies on base dir needs to be lazily loaded via default_factory.
    project: Project = field(default_factory=Project)
    dependency_groups: DependencyGroupResolver = DependencyGroupResolver({})
    tool: Tool = field(default_factory=Tool)


class GenConfig:
    """Generated configuration values."""
    path: Path  # The path used to generate the config.
    log_file: Path  # Filename of log file inside build_dir.
    installer_path: Path  # Filename of final installer file inside dist_dir.
    dest_dir: Path  # Subfolder of build_dir where files are copied.
    app_dir: Path  # Subfolder of dest_dir where app is stored.
    metadata_file: Path  # Filename of metadata file inside dest_dir.
    minimum_python: int  # Minimum python hex version for the app.
    extra_deps: tuple[Requirement, ...]  # Extra dependencies loaded from dependency groups.


class Config(GenConfig):
    name: str
    version: str
    description: str
    requires_python: SpecifierSet
    dependencies: list[Requirement]
    scripts: EntryPoints
    gui_scripts: EntryPoints
    entry_points: EntryPoints
    base_dir: Path
    build_dir: Path
    dist_dir: Path
    include: tuple[str, ...]
    exclude: tuple[str, ...]

    def __init__(self, config: ConfigFile, path: Path):
        self.path = path
        # Load values from config file.
        for name in get_annotations(self.__class__):
            self.set_attr_from_config(name, config.tool.appzip, config.project)
        # Add appzip dependencies.
        try:
            self.extra_deps = config.dependency_groups.resolve("appzip")
            self.dependencies.extend(self.extra_deps)
        except* LookupError:
            self.extra_deps = ()
        # Load project entry points if no appzip entry points are found.
        if not self.entry_points:
            # Load entry points from project table.
            if self.scripts or self.gui_scripts:
                self.entry_points.extend(ep.with_group("appzip.ep.console") for ep in self.scripts)
                self.entry_points.extend(ep.with_group("appzip.ep.console.w") for ep in self.gui_scripts)
            # Use __main__.py as an entry point.
            elif (self.base_dir / "__main__.py").exists():
                self.entry_points.append(EntryPoint(self.name, "__main__.py", "appzip.ep.console"))
            # Use __main__.pyw as an entry point.
            elif (self.base_dir / "__main__.pyw").exists():
                self.entry_points.append(EntryPoint(self.name, "__main__.pyw", "appzip.ep.console.w"))
            # No entry points found.
            else:
                missing = "__main__.py[w]" if self.path.is_dir() else "entry points"
                raise ValidationError(f"No {missing} found in {Format.path(self.path)}")
        # Validate filepath entry points.
        for ep in self.entry_points:
            ep.validate_path(self.base_dir)
        # Calculate generated values.
        self.log_file = self.build_dir / "build.log"
        self.installer_path = self.dist_dir / f"{self.name}{f"_{v}" if (v := self.version) else ""}_installer.pyz"
        self.dest_dir = self.build_dir / self.installer_path.stem
        self.app_dir = self.dest_dir / "app" / self.base_dir.name
        self.metadata_file = self.dest_dir / "metadata.json"
        major = int(PY_VER[0])
        if not (minor := next(self.requires_python.filter(range(14, 255), key=lambda i: f"{major}.{i}"), 0)):
            raise ValidationError(f"Minimum python version couldn't be determined from '{self.requires_python!s}'")
        self.minimum_python = int(f"{major:x}{minor:0>2x}00f0", 16)

    def set_attr_from_config(self, name: str, *tables: Struct):
        """Set attribute ``name`` from ``tables``, searching sequentially.

        Raise ``ValidationError`` if ``name`` isn't found.
        """
        for table in tables:
            if (value := getattr(table, name, None)) is not None:
                setattr(self, name, value)
                return
        raise ValidationError(f"Field '{name}' not found in config")

    def __rich_repr__(self):
        for name, value in vars(self).items():
            yield name, value

    @classmethod
    def load(cls, path: Path):
        """Load a ``Config`` object from the given file or directory."""
        # Resolve the path.
        try:
            path = path.resolve(strict=True)
        except OSError:
            raise ValidationError(f"'{path}' does not exist or contains symlink loops") from None
        # Find the config file.
        if path.is_dir():
            for config in (path / name for name in CONFIG_NAMES):
                if config.exists() and os.access(config, os.R_OK):
                    path = config
                    break
        # Update base directory.
        BaseDirPath.base = path if path.is_dir() else path.parent
        # Load the data if path is a file.
        data: str = ""
        if path.is_file():
            with open(path, encoding="utf-8") as file:
                data = file.read()
        # Decode the configuration and return the config object.
        return Config(toml.decode(data, type=ConfigFile, dec_hook=dec_hook), path)
