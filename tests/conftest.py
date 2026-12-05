import shutil

import pytest
from owlapy.class_expression import OWLClass
from owlapy.owl_individual import OWLNamedIndividual
from owlapy.owl_property import OWLObjectProperty

NS = "http://example.com/ontology#"


def pytest_collection_modifyitems(config, items):
    if shutil.which("java"):
        return
    skip = pytest.mark.skip(reason="Java is required for owlapy's JVM-backed features")
    for item in items:
        if "jvm" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def ns() -> str:
    return NS


@pytest.fixture
def cls():
    return lambda name: OWLClass(NS + name)


@pytest.fixture
def ind():
    return lambda name: OWLNamedIndividual(NS + name)


@pytest.fixture
def obj_prop():
    return lambda name: OWLObjectProperty(NS + name)
