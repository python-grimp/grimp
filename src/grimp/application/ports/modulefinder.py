from __future__ import annotations

import abc
from collections.abc import Set
from dataclasses import dataclass

from grimp.domain.valueobjects import Module

from .filesystem import AbstractFileSystem


@dataclass(frozen=True, order=True)
class ModuleFile:
    module: Module
    mtime: float


@dataclass(frozen=True, order=True)
class FoundPackage:
    """
    Set of modules found under a single package, together with metadata.

    For a standalone root module, directory is the Python source filename.
    """

    name: str
    directory: str
    module_files: Set[ModuleFile]
    namespace_packages: Set[str] = frozenset()


class AbstractModuleFinder(abc.ABC):
    """
    Finds Python modules inside a package.
    """

    @abc.abstractmethod
    def find_package(
        self, package_name: str, package_directory: str, file_system: AbstractFileSystem
    ) -> FoundPackage:
        """
        Search a package directory or standalone source file for Python modules.
        """
        raise NotImplementedError
