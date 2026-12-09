import importlib
import os
import zipfile

import pytest

from grimp import build_graph, exceptions


@pytest.fixture
def source_tree(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(tmp_path))

    def write_module(filename, source):
        path = tmp_path / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)
        importlib.invalidate_caches()
        return path

    return write_module


@pytest.mark.parametrize("include_external_packages", [False, True])
def test_standalone_root(source_tree, include_external_packages):
    source_tree("single_root.py", "import os.path\nraise RuntimeError('do not execute')\n")
    source_tree("unrelated.py", "this is not valid Python!")

    graph = build_graph(
        "single_root", include_external_packages=include_external_packages, cache_dir=None
    )

    assert graph.modules == (
        {"single_root", "os"} if include_external_packages else {"single_root"}
    )
    assert not graph.is_module_squashed("single_root")
    if include_external_packages:
        assert graph.is_module_squashed("os")
        assert graph.get_import_details(importer="single_root", imported="os") == [
            {
                "importer": "single_root",
                "imported": "os",
                "line_number": 1,
                "line_contents": "import os.path",
                "is_lazy": False,
            }
        ]


@pytest.mark.parametrize("reverse_roots", [False, True])
@pytest.mark.parametrize("include_external_packages", [False, True])
def test_standalone_root_with_a_package(source_tree, reverse_roots, include_external_packages):
    source_tree("single_app.py", "from companion import helper\n")
    source_tree("companion/__init__.py", "import single_app\n")
    source_tree("companion/helper.py", "import single_app\n")
    roots = ["single_app", "companion"]
    if reverse_roots:
        roots.reverse()

    graph = build_graph(
        *roots, include_external_packages=include_external_packages, cache_dir=None
    )

    assert graph.modules == {"single_app", "companion", "companion.helper"}
    assert graph.direct_import_exists(importer="single_app", imported="companion.helper")
    assert graph.direct_import_exists(importer="companion", imported="single_app")
    assert graph.direct_import_exists(importer="companion.helper", imported="single_app")
    assert all(not graph.is_module_squashed(module) for module in graph.modules)


def test_multiple_standalone_roots(source_tree):
    source_tree("single_one.py", "import single_two\n")
    source_tree("single_two.py", "from single_one import value\n")

    graph = build_graph("single_one", "single_two", cache_dir=None)

    assert graph.modules == {"single_one", "single_two"}
    assert graph.direct_import_exists(importer="single_one", imported="single_two")
    assert graph.direct_import_exists(importer="single_two", imported="single_one")


def test_standalone_root_in_a_namespace(source_tree):
    source_tree("single_ns/one.py", "from . import two\n")
    source_tree("single_ns/two.py", "from .one import value\n")

    graph = build_graph("single_ns.one", "single_ns.two", cache_dir=None)

    assert graph.modules == {"single_ns.one", "single_ns.two"}
    assert graph.direct_import_exists(importer="single_ns.one", imported="single_ns.two")
    assert graph.direct_import_exists(importer="single_ns.two", imported="single_ns.one")


@pytest.mark.parametrize("exclude_type_checking_imports", [False, True])
def test_standalone_root_type_checking_imports(source_tree, exclude_type_checking_imports):
    source_tree(
        "single_typed.py",
        "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import pathlib\n",
    )

    graph = build_graph(
        "single_typed",
        include_external_packages=True,
        exclude_type_checking_imports=exclude_type_checking_imports,
        cache_dir=None,
    )

    assert graph.modules == (
        {"single_typed", "typing"}
        if exclude_type_checking_imports
        else {"single_typed", "typing", "pathlib"}
    )


def test_standalone_root_cache_tracks_the_source_file(source_tree, tmp_path):
    path = source_tree("single_cached.py", "import os\n")
    cache_dir = str(tmp_path / "cache")

    first = build_graph("single_cached", include_external_packages=True, cache_dir=cache_dir)
    cached = build_graph("single_cached", include_external_packages=True, cache_dir=cache_dir)
    assert first.modules == cached.modules == {"single_cached", "os"}

    old_mtime = path.stat().st_mtime
    path.write_text("import pathlib\n")
    os.utime(path, (old_mtime + 10, old_mtime + 10))

    updated = build_graph("single_cached", include_external_packages=True, cache_dir=cache_dir)
    assert updated.modules == {"single_cached", "pathlib"}
    assert updated.direct_import_exists(importer="single_cached", imported="pathlib")


@pytest.mark.parametrize("module", ["sys", "math", "testpackage.one"])
def test_roots_without_standalone_python_source_are_rejected(module):
    with pytest.raises(exceptions.NotATopLevelModule):
        build_graph(module, cache_dir=None)


@pytest.mark.parametrize("include_external_packages", [False, True])
@pytest.mark.parametrize(
    "import_statement", ["from . import x", "from .. import x", "from .x import y"]
)
def test_standalone_root_ignores_relative_imports_beyond_top_level(
    source_tree, include_external_packages, import_statement
):
    source_tree("single_relative.py", f"{import_statement}\nimport os\n")

    graph = build_graph(
        "single_relative", include_external_packages=include_external_packages, cache_dir=None
    )

    assert graph.modules == (
        {"single_relative", "os"} if include_external_packages else {"single_relative"}
    )


@pytest.mark.parametrize("include_external_packages", [False, True])
def test_standalone_root_in_a_namespace_ignores_relative_imports_beyond_top_level(
    source_tree, include_external_packages
):
    source_tree("single_ns_rel/one.py", "from .. import x\nfrom ... import y\nfrom . import two\n")
    source_tree("single_ns_rel/two.py", "")

    graph = build_graph(
        "single_ns_rel.one",
        "single_ns_rel.two",
        include_external_packages=include_external_packages,
        cache_dir=None,
    )

    assert graph.modules == {"single_ns_rel.one", "single_ns_rel.two"}
    assert graph.direct_import_exists(importer="single_ns_rel.one", imported="single_ns_rel.two")


@pytest.mark.parametrize("include_external_packages", [False, True])
def test_package_ignores_relative_imports_beyond_top_level(source_tree, include_external_packages):
    source_tree("single_pkg_rel/__init__.py", "from .. import x\nfrom . import child\n")
    source_tree("single_pkg_rel/child.py", "from ... import y\nfrom .. import single_pkg_rel\n")

    graph = build_graph(
        "single_pkg_rel", include_external_packages=include_external_packages, cache_dir=None
    )

    assert graph.modules == {"single_pkg_rel", "single_pkg_rel.child"}
    assert graph.direct_import_exists(importer="single_pkg_rel", imported="single_pkg_rel.child")


def test_standalone_root_inside_a_zip_archive_is_rejected(tmp_path, monkeypatch):
    archive = tmp_path / "bundle.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("single_zipped.py", "import os\n")
    monkeypatch.syspath_prepend(str(archive))
    importlib.invalidate_caches()

    with pytest.raises(exceptions.NotATopLevelModule):
        build_graph("single_zipped", cache_dir=None)
