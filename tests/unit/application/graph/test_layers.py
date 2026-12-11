from __future__ import annotations

import itertools
import logging
import re
from collections.abc import Iterable

import pytest

from grimp import PackageDependency, Route
from grimp.application.graph import ImportGraph
from grimp.domain.valueobjects import Layer
from grimp.exceptions import NoSuchContainer


class TestSingleOrNoContainer:
    @pytest.mark.parametrize("specify_container", (True, False))
    def test_no_illegal_imports(self, specify_container: bool):
        graph = self._build_legal_graph()

        result = self._analyze(graph, specify_container=specify_container)

        assert result == set()

    @pytest.mark.parametrize(
        "specify_container",
        (
            True,
            False,
        ),
    )
    @pytest.mark.parametrize(
        "importer",
        ("mypackage.medium", "mypackage.medium.orange", "mypackage.medium.orange.beta"),
    )
    @pytest.mark.parametrize(
        "imported",
        ("mypackage.high", "mypackage.high.yellow", "mypackage.high.yellow.alpha"),
    )
    def test_direct_illegal_within_one_package(
        self, specify_container: bool, importer: str, imported: str
    ):
        graph = self._build_legal_graph()
        graph.add_import(importer=importer, imported=imported)

        result = self._analyze(graph, specify_container=specify_container)
        assert result == {
            PackageDependency.new(
                importer="mypackage.medium",
                imported="mypackage.high",
                routes={Route.single_chained(importer, imported)},
            ),
        }

    @pytest.mark.parametrize("specify_container", (True, False))
    @pytest.mark.parametrize(
        "start",
        ("mypackage.medium", "mypackage.medium.orange", "mypackage.medium.orange.beta"),
    )
    @pytest.mark.parametrize(
        "end",
        ("mypackage.high", "mypackage.high.yellow", "mypackage.high.yellow.alpha"),
    )
    @pytest.mark.parametrize(
        "route_middle",
        [
            ["mypackage.nickel"],
            ["mypackage.bismuth", "mypackage.gold"],
            [
                "mypackage.iron",
                "mypackage.gold.alpha",
                "mypackage.plutonium.yellow.beta",
            ],
            [
                "mypackage.boron.purple",
                "mypackage.iron",
                "mypackage.boron.green",
                "mypackage.boron.green.gamma",
            ],
        ],
    )
    def test_indirect_illegal_within_one_package(
        self, specify_container: bool, start: str, end: str, route_middle: list[str]
    ):
        graph = self._build_legal_graph()
        import_pairs = itertools.pairwise([start, *route_middle, end])
        for importer, imported in import_pairs:
            graph.add_import(importer=importer, imported=imported)

        result = self._analyze(graph, specify_container=specify_container)

        assert result == {
            PackageDependency.new(
                importer="mypackage.medium",
                imported="mypackage.high",
                routes={
                    Route.new(
                        heads={start},
                        middle=route_middle,
                        tails={end},
                    ),
                },
            )
        }

    def test_two_package_dependencies(self):
        graph = self._build_legal_graph()
        graph.add_import(importer="mypackage.low.white", imported="mypackage.medium.orange.beta")
        graph.add_import(importer="mypackage.medium.orange", imported="mypackage.high.green")

        result = self._analyze(graph)

        assert result == {
            PackageDependency.new(
                importer="mypackage.low",
                imported="mypackage.medium",
                routes={
                    Route.single_chained("mypackage.low.white", "mypackage.medium.orange.beta"),
                },
            ),
            PackageDependency.new(
                importer="mypackage.medium",
                imported="mypackage.high",
                routes={
                    Route.single_chained("mypackage.medium.orange", "mypackage.high.green"),
                },
            ),
        }

    def test_multiple_illegal_routes_same_ends(self):
        graph = self._build_legal_graph()
        # Route 1.
        graph.add_import(importer="mypackage.medium.orange", imported="mypackage.tungsten")
        graph.add_import(importer="mypackage.tungsten", imported="mypackage.copper")
        graph.add_import(importer="mypackage.copper", imported="mypackage.high.green")
        # Route 2.
        graph.add_import(importer="mypackage.medium.orange", imported="mypackage.gold.delta")
        graph.add_import(importer="mypackage.gold.delta", imported="mypackage.high.green")

        result = self._analyze(graph)

        assert result == {
            PackageDependency.new(
                importer="mypackage.medium",
                imported="mypackage.high",
                routes={
                    Route.single_chained(
                        "mypackage.medium.orange",
                        "mypackage.tungsten",
                        "mypackage.copper",
                        "mypackage.high.green",
                    ),
                    Route.single_chained(
                        "mypackage.medium.orange",
                        "mypackage.gold.delta",
                        "mypackage.high.green",
                    ),
                },
            ),
        }

    def test_multiple_illegal_routes_different_ends_in_same_layer(self):
        graph = self._build_legal_graph()
        # Route 1.
        graph.add_import(importer="mypackage.medium.orange", imported="mypackage.tungsten")
        graph.add_import(importer="mypackage.tungsten", imported="mypackage.copper")
        graph.add_import(importer="mypackage.copper", imported="mypackage.high.green")
        # Route 2.
        graph.add_import(importer="mypackage.medium.orange.beta", imported="mypackage.gold.delta")
        graph.add_import(importer="mypackage.gold.delta", imported="mypackage.high.yellow")

        result = self._analyze(graph)

        assert result == {
            PackageDependency.new(
                importer="mypackage.medium",
                imported="mypackage.high",
                routes={
                    Route.single_chained(
                        "mypackage.medium.orange",
                        "mypackage.tungsten",
                        "mypackage.copper",
                        "mypackage.high.green",
                    ),
                    Route.single_chained(
                        "mypackage.medium.orange.beta",
                        "mypackage.gold.delta",
                        "mypackage.high.yellow",
                    ),
                },
            ),
        }

    def test_illegal_route_with_extra_ends(self):
        graph = self._build_legal_graph()
        # Route 1.
        graph.add_import(importer="mypackage.medium.orange", imported="mypackage.tungsten")
        graph.add_import(importer="mypackage.tungsten", imported="mypackage.copper")
        graph.add_import(importer="mypackage.copper", imported="mypackage.high.green")
        # Extra firsts.
        graph.add_import(importer="mypackage.medium.orange.beta", imported="mypackage.tungsten")
        graph.add_import(importer="mypackage.medium.red", imported="mypackage.tungsten")
        # Extra lasts.
        graph.add_import(importer="mypackage.copper", imported="mypackage.high")
        graph.add_import(importer="mypackage.copper", imported="mypackage.high.yellow.alpha")

        result = self._analyze(graph)

        assert result == {
            PackageDependency.new(
                importer="mypackage.medium",
                imported="mypackage.high",
                routes={
                    Route.new(
                        heads={
                            "mypackage.medium.orange",
                            "mypackage.medium.orange.beta",
                            "mypackage.medium.red",
                        },
                        middle=(
                            "mypackage.tungsten",
                            "mypackage.copper",
                        ),
                        tails={
                            "mypackage.high.green",
                            "mypackage.high",
                            "mypackage.high.yellow.alpha",
                        },
                    ),
                },
            ),
        }

    def test_finds_two_equal_routes(self):
        graph = ImportGraph()
        graph.add_module("low")
        graph.add_module("high")

        source, destination = "low.blue", "high.green"
        a, b = "a", "b"
        c, d = "c", "d"

        # Add first chain.
        graph.add_import(importer=source, imported=a)
        graph.add_import(importer=a, imported=b)
        graph.add_import(importer=b, imported=destination)

        # Add a second chain of equal length.
        graph.add_import(importer=source, imported=c)
        graph.add_import(importer=c, imported=d)
        graph.add_import(importer=d, imported=destination)

        result = graph.find_illegal_dependencies_for_layers(
            layers=("high", "low"),
        )

        assert result == {
            PackageDependency.new(
                importer="low",
                imported="high",
                routes={
                    Route.single_chained(source, a, b, destination),
                    Route.single_chained(source, c, d, destination),
                },
            ),
        }

    def test_longer_forked_routes_dont_appear(self):
        graph = ImportGraph()
        graph.add_module("low")
        graph.add_module("high")

        source, destination = "low.blue", "high.green"
        a, b, c, d = "a", "b", "c", "d"

        # Add first chain.
        graph.add_import(importer=source, imported=a)
        graph.add_import(importer=a, imported=b)
        graph.add_import(importer=b, imported=destination)

        # Fork the chain, with a longer journey to the destination.
        graph.add_import(importer=a, imported=c)
        graph.add_import(importer=c, imported=d)
        graph.add_import(importer=d, imported="high.green")

        result = graph.find_illegal_dependencies_for_layers(
            layers=("high", "low"),
        )

        assert result == {
            PackageDependency.new(
                importer="low",
                imported="high",
                routes={
                    Route.single_chained(source, a, b, destination),
                },
            ),
        }

    def test_demonstrate_nondeterminism_with_equal_length_forked_routes(self):
        """
        This test demonstrates that the result is unfortunately nondeterministic
        when there are two equal-length forked chains.
        """
        graph = ImportGraph()
        graph.add_module("low")
        graph.add_module("high")

        source, destination = "low.blue", "high.green"
        a, b, c = "a", "b", "c"

        # Add first chain.
        graph.add_import(importer=source, imported=a)
        graph.add_import(importer=a, imported=b)
        graph.add_import(importer=b, imported=destination)

        # Fork the chain, with an equal length to the destination.
        graph.add_import(importer=a, imported=c)
        graph.add_import(importer=c, imported=destination)

        result = graph.find_illegal_dependencies_for_layers(
            layers=("high", "low"),
        )

        first_option = {
            PackageDependency.new(
                importer="low",
                imported="high",
                routes={
                    Route.single_chained(source, a, b, destination),
                },
            ),
        }

        second_option = {
            PackageDependency.new(
                importer="low",
                imported="high",
                routes={
                    Route.single_chained(source, a, c, destination),
                },
            ),
        }

        assert result in (first_option, second_option)

    def _build_legal_graph(self):
        graph = ImportGraph()
        for module in (
            "mypackage",
            "mypackage.high",
            "mypackage.high.green",
            "mypackage.high.blue",
            "mypackage.high.yellow",
            "mypackage.high.yellow.alpha",
            "mypackage.medium",
            "mypackage.medium.orange",
            "mypackage.medium.orange.beta",
            "mypackage.medium.red",
            "mypackage.low",
            "mypackage.low.black",
            "mypackage.low.white",
            "mypackage.low.white.gamma",
        ):
            graph.add_module(module)

        # Add some 'legal' imports.
        graph.add_import(importer="mypackage.high.green", imported="mypackage.medium.orange")
        graph.add_import(importer="mypackage.high.green", imported="mypackage.low.white.gamma")
        graph.add_import(importer="mypackage.medium.orange", imported="mypackage.low.white")
        graph.add_import(importer="mypackage.high.blue", imported="mypackage.utils")
        graph.add_import(importer="mypackage.utils", imported="mypackage.medium.red")

        return graph

    def _analyze(
        self, graph: ImportGraph, specify_container: bool = False
    ) -> set[PackageDependency]:
        if specify_container:
            return graph.find_illegal_dependencies_for_layers(
                layers=("high", "medium", "low"),
                containers={"mypackage"},
            )
        else:
            return graph.find_illegal_dependencies_for_layers(
                layers=("mypackage.high", "mypackage.medium", "mypackage.low"),
            )


class TestIndependentLayers:
    @pytest.mark.parametrize("specify_container", (True, False))
    def test_no_illegal_imports(self, specify_container: bool):
        graph = self._build_legal_graph()

        result = self._analyze(graph, specify_container=specify_container)

        assert result == set()

    @pytest.mark.parametrize(
        "sequence_type, expect_independent",
        (
            (lambda layers: Layer(*layers), True),
            (lambda layers: Layer(*layers, independent=False), False),
            (set, True),
            (frozenset, True),
            (tuple, True),
            (list, True),
        ),
    )
    @pytest.mark.parametrize(
        "specify_container",
        (
            True,
            False,
        ),
    )
    @pytest.mark.parametrize(
        "importer",
        ("mypackage.foo", "mypackage.foo.orange", "mypackage.foo.orange.beta"),
    )
    @pytest.mark.parametrize(
        "imported",
        ("mypackage.bar", "mypackage.bar.brown", "mypackage.bar.brown.beta"),
    )
    def test_direct_illegal_between_sibling_layers_iff_independent(
        self,
        sequence_type: type,
        expect_independent: bool,
        specify_container: bool,
        importer: str,
        imported: str,
    ):
        graph = self._build_legal_graph()
        graph.add_import(importer=importer, imported=imported)

        result = self._analyze(
            graph, specify_container=specify_container, sequence_type=sequence_type
        )

        if expect_independent:
            assert result == {
                PackageDependency.new(
                    importer="mypackage.foo",
                    imported="mypackage.bar",
                    routes={Route.single_chained(importer, imported)},
                ),
            }
        else:
            assert not result

    @pytest.mark.parametrize("specify_container", (True, False))
    @pytest.mark.parametrize(
        "start",
        ("mypackage.foo", "mypackage.foo.orange", "mypackage.foo.orange.beta"),
    )
    @pytest.mark.parametrize(
        "end",
        ("mypackage.bar", "mypackage.bar.brown", "mypackage.bar.brown.beta"),
    )
    @pytest.mark.parametrize(
        "route_middle",
        [
            ["mypackage.nickel"],
            ["mypackage.bismuth", "mypackage.gold"],
            [
                "mypackage.iron",
                "mypackage.gold.alpha",
                "mypackage.plutonium.yellow.beta",
            ],
            [
                "mypackage.boron.purple",
                "mypackage.iron",
                "mypackage.boron.green",
                "mypackage.boron.green.gamma",
            ],
        ],
    )
    def test_indirect_illegal_within_one_package(
        self, specify_container: bool, start: str, end: str, route_middle: list[str]
    ):
        graph = self._build_legal_graph()
        import_pairs = itertools.pairwise([start, *route_middle, end])
        for importer, imported in import_pairs:
            graph.add_import(importer=importer, imported=imported)

        result = self._analyze(graph, specify_container=specify_container)

        assert result == {
            PackageDependency.new(
                importer="mypackage.foo",
                imported="mypackage.bar",
                routes={
                    Route.new(
                        heads={start},
                        middle=route_middle,
                        tails={end},
                    ),
                },
            )
        }

    @pytest.mark.parametrize(
        "blue_module",
        ("mypackage.blue", "mypackage.blue.alpha"),
    )
    @pytest.mark.parametrize(
        "green_module",
        ("mypackage.green", "mypackage.green.beta"),
    )
    @pytest.mark.parametrize(
        "yellow_module",
        ("mypackage.yellow", "mypackage.yellow.gamma"),
    )
    def test_chains_via_other_independent_modules_are_not_included(
        self, blue_module, green_module, yellow_module
    ):
        graph = ImportGraph()
        for module in (
            "mypackage",
            "mypackage.high",
            "mypackage.blue",
            "mypackage.blue.alpha",
            "mypackage.blue.beta",
            "mypackage.blue.beta.foo",
            "mypackage.green",
            "mypackage.yellow",
            "mypackage.yellow.gamma",
            "mypackage.yellow.delta",
            "mypackage.low",
        ):
            graph.add_module(module)
        graph.add_import(
            importer=blue_module,
            imported=green_module,
            line_number=10,
            line_contents="-",
        )
        graph.add_import(
            importer=yellow_module,
            imported=blue_module,
            line_number=11,
            line_contents="-",
        )

        result = graph.find_illegal_dependencies_for_layers(
            layers=("high", {"blue", "green", "yellow"}, "low"),
            containers={"mypackage"},
        )

        assert result == {
            PackageDependency.new(
                importer="mypackage.blue",
                imported="mypackage.green",
                routes={
                    Route.single_chained(blue_module, green_module),
                },
            ),
            PackageDependency.new(
                importer="mypackage.yellow",
                imported="mypackage.blue",
                routes={
                    Route.single_chained(yellow_module, blue_module),
                },
            ),
        }

    def _build_legal_graph(self):
        graph = ImportGraph()
        for module in (
            "mypackage",
            "mypackage.high",
            "mypackage.high.green",
            "mypackage.high.blue",
            "mypackage.high.yellow",
            "mypackage.high.yellow.alpha",
            "mypackage.foo",
            "mypackage.foo.orange",
            "mypackage.foo.orange.beta",
            "mypackage.foo.red",
            "mypackage.bar",
            "mypackage.bar.brown",
            "mypackage.bar.brown.beta",
            "mypackage.low",
            "mypackage.low.black",
            "mypackage.low.white",
            "mypackage.low.white.gamma",
            "mypackage.utils",
        ):
            graph.add_module(module)

        # Add some 'legal' imports.
        graph.add_import(importer="mypackage.high.green", imported="mypackage.foo.orange")
        graph.add_import(importer="mypackage.high.green", imported="mypackage.low.white.gamma")
        graph.add_import(importer="mypackage.foo.orange", imported="mypackage.low.white")
        graph.add_import(importer="mypackage.high.blue", imported="mypackage.utils")
        graph.add_import(importer="mypackage.utils", imported="mypackage.bar.brown")

        return graph

    def _analyze(
        self, graph: ImportGraph, specify_container: bool = False, sequence_type: type = set
    ) -> set[PackageDependency]:
        if specify_container:
            return graph.find_illegal_dependencies_for_layers(
                layers=("high", sequence_type({"foo", "bar"}), "low"),
                containers={"mypackage"},
            )
        else:
            return graph.find_illegal_dependencies_for_layers(
                layers=(
                    "mypackage.high",
                    sequence_type({"mypackage.foo", "mypackage.bar"}),
                    "mypackage.low",
                ),
            )


class TestMultiplePackages:
    @pytest.mark.parametrize(
        "importer",
        ("medium", "medium.orange", "medium.orange.beta"),
    )
    @pytest.mark.parametrize(
        "imported",
        ("high", "high.yellow", "high.yellow.alpha"),
    )
    def test_direct_illegal_across_two_packages(self, importer: str, imported: str):
        graph = self._build_legal_graph()
        graph.add_import(importer=importer, imported=imported)

        result = self._analyze(graph)

        assert result == {
            PackageDependency.new(
                importer="medium",
                imported="high",
                routes={Route.single_chained(importer, imported)},
            ),
        }

    @pytest.mark.parametrize(
        "start",
        ("medium", "medium.orange", "medium.orange.beta"),
    )
    @pytest.mark.parametrize(
        "end",
        ("high", "high.yellow", "high.yellow.alpha"),
    )
    @pytest.mark.parametrize(
        "route_middle",
        [
            ["nickel"],
            ["bismuth", "gold"],
            [
                "iron",
                "gold.alpha",
                "plutonium.yellow.beta",
            ],
            [
                "boron.purple",
                "iron",
                "boron.green",
                "boron.green.gamma",
            ],
        ],
    )
    def test_indirect_illegal_across_two_packages(
        self, start: str, end: str, route_middle: list[str]
    ):
        graph = self._build_legal_graph()
        import_pairs = itertools.pairwise([start, *route_middle, end])
        for importer, imported in import_pairs:
            graph.add_import(importer=importer, imported=imported)

        result = self._analyze(graph)

        assert result == {
            PackageDependency.new(
                importer="medium",
                imported="high",
                routes={
                    Route.new(
                        heads={start},
                        middle=route_middle,
                        tails={end},
                    ),
                },
            )
        }

    def _build_legal_graph(self):
        graph = ImportGraph()
        for module in (
            "high",
            "high.green",
            "high.blue",
            "high.yellow",
            "high.yellow.alpha",
            "medium",
            "medium.orange",
            "medium.orange.beta",
            "medium.red",
            "low",
            "low.black",
            "low.white",
            "low.white.gamma",
        ):
            graph.add_module(module)

        # Add some 'legal' imports.
        graph.add_import(importer="high.green", imported="medium.orange")
        graph.add_import(importer="high.green", imported="low.white.gamma")
        graph.add_import(importer="medium.orange", imported="low.white")
        graph.add_import(importer="high.blue", imported="utils")
        graph.add_import(importer="utils", imported="medium.red")

        return graph

    def _analyze(self, graph: ImportGraph) -> set[PackageDependency]:
        return graph.find_illegal_dependencies_for_layers(
            layers=("high", "medium", "low"),
        )


class TestMultipleContainers:
    def test_no_illegal_imports(self):
        graph = self._build_legal_graph()

        result = self._analyze(graph)

        assert result == set()

    def test_multiple_illegal_imports(self):
        graph = self._build_legal_graph()
        graph.add_import(importer="one.low.white", imported="one.high.green")
        graph.add_import(
            importer="one.low.white",
            imported="two.medium.pink",
        )
        graph.add_import(
            importer="two.medium.pink",
            imported="one.high.green",
        )
        graph.add_import(importer="one.low.white", imported="one.high.brown")
        graph.add_import(importer="two.medium.pink.delta", imported="two.high.yellow.gamma")

        result = self._analyze(graph)

        assert result == {
            PackageDependency.new(
                importer="one.low",
                imported="one.high",
                routes={
                    Route.single_chained("one.low.white", "one.high.green"),
                    Route.single_chained("one.low.white", "one.high.brown"),
                    Route.new(
                        heads={"one.low.white"},
                        middle=("two.medium.pink",),
                        # N.B. two.medium.pink ->  one.high.blue is in the
                        # legal imports added in _build_legal_graph.
                        tails={"one.high.green", "one.high.blue"},
                    ),
                },
            ),
            PackageDependency.new(
                importer="two.medium",
                imported="two.high",
                routes={
                    Route.single_chained("two.medium.pink.delta", "two.high.yellow.gamma"),
                },
            ),
        }

    def _build_legal_graph(self):
        graph = ImportGraph()
        for module in (
            "one",
            "one.high",
            "one.high.green",
            "one.high.blue",
            "one.high.yellow",
            "one.high.yellow.alpha",
            "one.medium",
            "one.medium.orange",
            "one.medium.orange.beta",
            "one.medium.red",
            "one.low",
            "one.low.black",
            "one.low.white",
            "one.low.white.gamma",
            "two",
            "two.high",
            "two.high.brown",
            "two.high.yellow",
            "two.high.yellow.gamma",
            "two.medium",
            "two.medium.pink",
            "two.medium.pink.delta",
            "two.medium.purple",
            "two.low",
            "two.low.black",
            "two.low.black.epsilon",
        ):
            graph.add_module(module)

        # Add some 'legal' imports.
        graph.add_import(importer="one.high.yellow", imported="one.low.white.gamma")
        graph.add_import(importer="one.high.brown", imported="one.utils")
        graph.add_import(importer="one.utils", imported="one.medium.pink")
        graph.add_import(importer="two.medium", imported="two.low")
        graph.add_import(importer="two.medium.purple", imported="two.low")
        graph.add_import(importer="two.medium", imported="two.low.black.epsilon")
        # Imports between low layers to high layers across containers aren't illegal.
        graph.add_import(importer="two.medium.pink", imported="one.high.blue")

        return graph

    def _analyze(self, graph: ImportGraph) -> set[PackageDependency]:
        return graph.find_illegal_dependencies_for_layers(
            layers=("high", "medium", "low"),
            containers={"one", "two"},
        )


class TestInvalidContainers:
    @pytest.mark.parametrize("missing_container", ("one", "two"))
    def test_single_missing_container(self, missing_container: str):
        graph = ImportGraph()
        containers = {"one", "two"}

        for container in containers - {missing_container}:
            graph.add_module(container)

        with pytest.raises(
            NoSuchContainer, match=f"Container {missing_container} does not exist."
        ):
            graph.find_illegal_dependencies_for_layers(
                layers=("high", "medium", "low"),
                containers=containers,
            )


class TestInvalidLayers:
    def test_module_in_multiple_layers_raises_value_error(self):
        graph = ImportGraph()
        graph.add_module("mypackage")
        graph.add_module("mypackage.foo")
        graph.add_module("mypackage.bar")

        with pytest.raises(
            ValueError,
            match=re.escape(
                "Modules can only belong to one layer, but the following appear in "
                "more than one: 'mypackage.foo'."
            ),
        ):
            graph.find_illegal_dependencies_for_layers(
                layers=("mypackage.foo", "mypackage.bar", "mypackage.foo"),
            )

    def test_module_shared_across_sibling_layers_raises_value_error(self):
        graph = ImportGraph()

        with pytest.raises(
            ValueError,
            match=re.escape(
                "Modules can only belong to one layer, but the following appear in "
                "more than one: 'shared'."
            ),
        ):
            graph.find_illegal_dependencies_for_layers(
                layers=(Layer("high", "shared"), Layer("shared", "low")),
            )

    def test_multiple_duplicate_modules_raises_value_error(self):
        graph = ImportGraph()

        with pytest.raises(
            ValueError,
            match=re.escape(
                "Modules can only belong to one layer, but the following appear in "
                "more than one: 'blue', 'red', 'yellow'."
            ),
        ):
            graph.find_illegal_dependencies_for_layers(
                layers=(
                    Layer("one", "blue"),
                    Layer("blue", "two", "three", "yellow"),
                    # Note that green doesn't cause an error as these are stored as a set.
                    Layer("green", "four", "green"),
                    Layer("five"),
                    Layer("red"),
                    Layer("yellow"),
                    Layer("red"),
                ),
            )

    def test_overlapping_layers_raises_value_error_without_ignore_overlap_suggestion(self):
        graph = ImportGraph()
        graph.add_module("mypackage")
        graph.add_module("mypackage.inner")
        graph.add_module("mypackage.inner.blue")
        graph.add_module("mypackage.green")
        graph.add_import(importer="mypackage.green", imported="mypackage.inner.blue")

        # find_illegal_dependencies_for_layers doesn't take an ignore_overlap argument,
        # so the error shouldn't suggest passing one.
        with pytest.raises(ValueError, match=r"^Modules overlap\.$"):
            graph.find_illegal_dependencies_for_layers(
                layers=("mypackage", "mypackage.inner"),
            )


# TODO: move test to within Rust.
@pytest.mark.skip(reason="This only passes if run on its own, due to pyo3_log caching.")
class TestLogging:
    def test_permutation_logging(self, caplog):
        caplog.set_level(logging.INFO)
        graph = ImportGraph()
        for module in (
            "mypackage.one",
            "mypackage.one.high",
            "mypackage.one.medium",
            "mypackage.one.low",
            "mypackage.two",
            "mypackage.two.high",
            "mypackage.two.medium",
            "mypackage.two.low",
        ):
            graph.add_module(module)
        # Add some illegal imports.
        graph.add_import(
            importer="mypackage.one.low.blue.gamma",
            imported="mypackage.one.medium.orange",
        )
        graph.add_import(
            importer="mypackage.two.medium.green.beta",
            imported="mypackage.two.high.red",
        )
        graph.add_import(importer="mypackage.two.medium.green", imported="mypackage.one.low.white")
        graph.add_import(importer="mypackage.one.low.white", imported="mypackage.two.high.red")

        graph.find_illegal_dependencies_for_layers(
            layers=("high", "medium", "low"),
            containers={"mypackage.one", "mypackage.two"},
        )

        without_timing_regex = re.compile(r"in (\d*)s")
        log_messages_without_timing = {
            re.sub(without_timing_regex, "in <time>s", m) for m in caplog.messages
        }
        assert set(log_messages_without_timing) == {
            "Using Rust to find illegal dependencies.",
            "Searching for import chains from mypackage.one.medium to mypackage.one.high...",
            "Found 0 illegal routes in <time>s.",
            "Searching for import chains from mypackage.one.low to mypackage.one.high...",
            "Found 0 illegal routes in <time>s.",
            "Searching for import chains from mypackage.one.low to mypackage.one.medium...",
            "Found 1 illegal route in <time>s.",
            "Searching for import chains from mypackage.two.medium to mypackage.two.high...",
            "Found 2 illegal routes in <time>s.",
            "Searching for import chains from mypackage.two.low to mypackage.two.high...",
            "Found 0 illegal routes in <time>s.",
            "Searching for import chains from mypackage.two.low to mypackage.two.medium...",
            "Found 0 illegal routes in <time>s.",
        }


class TestMissingLayers:
    @pytest.mark.parametrize("specify_container", (True, False))
    def test_missing_layer_is_ignored_with_single_or_no_container(self, specify_container: bool):
        graph = ImportGraph()

        # Add an import, but the rest of the layers don't exist.
        graph.add_module("mypackage")
        graph.add_module("mypackage.medium")
        graph.add_module("mypackage.high")
        graph.add_import(importer="mypackage.medium.blue", imported="mypackage.high.green")

        if specify_container:
            result = graph.find_illegal_dependencies_for_layers(
                layers=("high", "medium", "low"),
                containers={"mypackage"},
            )
        else:
            result = graph.find_illegal_dependencies_for_layers(
                layers=("mypackage.high", "mypackage.medium", "mypackage.low"),
            )

        assert result == {
            PackageDependency.new(
                importer="mypackage.medium",
                imported="mypackage.high",
                routes={Route.single_chained("mypackage.medium.blue", "mypackage.high.green")},
            )
        }

    def test_missing_layer_is_ignored_with_multiple_containers(self):
        graph = ImportGraph()
        containers = {"one", "two"}
        for container in containers:
            graph.add_module(container)

        # Add an import, but the rest of the layers don't exist.
        graph.add_module("two.medium")
        graph.add_module("two.high")
        graph.add_import(importer="two.medium.blue", imported="two.high.green")

        result = graph.find_illegal_dependencies_for_layers(
            layers=("high", "medium", "low"),
            containers=containers,
        )

        assert result == {
            PackageDependency.new(
                importer="two.medium",
                imported="two.high",
                routes={Route.single_chained("two.medium.blue", "two.high.green")},
            )
        }


class TestClosedLayers:
    @pytest.mark.parametrize(
        "importer, imported, expect_ok",
        [
            # Legal imports (sample)
            ("highest", "high", True),
            ("highest", "mid", True),
            ("mid", "lowest", True),
            # Illegal imports (exhaustive)
            ("highest", "low", False),
            ("highest", "lowest", False),
            ("high", "low", False),
            ("high", "lowest", False),
        ],
    )
    def test_one_closed_layer(self, importer, imported, expect_ok):
        layers = [
            Layer("highest"),
            Layer("high"),
            Layer("mid", closed=True),
            Layer("low"),
            Layer("lowest"),
        ]
        graph = self._build_layers(layers)

        graph.add_import(importer=importer, imported=imported)

        result = graph.find_illegal_dependencies_for_layers(layers)

        if expect_ok:
            assert result == set()
        else:
            assert result == {
                PackageDependency.new(
                    importer=importer,
                    imported=imported,
                    routes={Route.single_chained(importer, imported)},
                ),
            }

    @pytest.mark.parametrize(
        "importer, imported, expect_ok",
        [
            ("highest", "high", True),
            ("highest", "mid", False),
            ("highest", "low", False),
            ("highest", "lowest", False),
            ("high", "mid", True),
            ("high", "low", True),
            ("high", "lowest", False),
            ("mid", "low", True),
            ("mid", "lowest", False),
            ("low", "lowest", True),
        ],
    )
    def test_two_closed_layers(self, importer, imported, expect_ok):
        layers = [
            Layer("highest"),
            Layer("high", closed=True),
            Layer("mid"),
            Layer("low", closed=True),
            Layer("lowest"),
        ]
        graph = self._build_layers(layers)

        graph.add_import(importer=importer, imported=imported)

        result = graph.find_illegal_dependencies_for_layers(layers)

        if expect_ok:
            assert result == set()
        else:
            assert result == {
                PackageDependency.new(
                    importer=importer,
                    imported=imported,
                    routes={Route.single_chained(importer, imported)},
                ),
            }

    @pytest.mark.parametrize(
        "importer, imported, expect_ok",
        [
            ("high", "mid_high", True),
            ("high", "mid_low", False),
            ("high", "low", False),
            ("mid_high", "mid_low", True),
            ("mid_high", "low", False),
            ("mid_low", "low", True),
        ],
    )
    def test_two_consecutive_closed_layers(self, importer, imported, expect_ok):
        layers = [
            Layer("high"),
            Layer("mid_high", closed=True),
            Layer("mid_low", closed=True),
            Layer("low"),
        ]
        graph = self._build_layers(layers)

        graph.add_import(importer=importer, imported=imported)

        result = graph.find_illegal_dependencies_for_layers(layers)

        if expect_ok:
            assert result == set()
        else:
            assert result == {
                PackageDependency.new(
                    importer=importer,
                    imported=imported,
                    routes={Route.single_chained(importer, imported)},
                ),
            }

    def test_indirect_import_cannot_bypass_closed_layer(self):
        layers = [
            Layer("high"),
            Layer("mid", closed=True),
            Layer("low"),
        ]
        graph = self._build_layers(layers)

        graph.add_module("other")
        graph.add_import(importer="high", imported="other")
        graph.add_import(importer="other", imported="low")

        result = graph.find_illegal_dependencies_for_layers(layers)

        assert result == {
            PackageDependency.new(
                importer="high",
                imported="low",
                routes={Route.single_chained("high", "other", "low")},
            ),
        }

    def _build_layers(self, layers: Iterable[Layer]):
        graph = ImportGraph()

        modules = []
        for layer in layers:
            assert len(layer.module_tails) == 1
            module = next(iter(layer.module_tails))
            graph.add_module(module)
            modules.append(module)

        # Legal imports, from higher layer to immediate lower layer
        for higher_module, lower_module in itertools.pairwise(modules):
            graph.add_import(importer=higher_module, imported=lower_module)

        return graph
