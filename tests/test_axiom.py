import pytest
from owlapy.class_expression import (
    OWLObjectComplementOf,
    OWLObjectIntersectionOf,
    OWLObjectOneOf,
    OWLObjectSomeValuesFrom,
)
from owlapy.owl_axiom import (
    OWLClassAssertionAxiom,
    OWLDisjointClassesAxiom,
    OWLEquivalentClassesAxiom,
    OWLSubClassOfAxiom,
    OWLSubObjectPropertyOfAxiom,
)

from ontoman.axiom import (
    is_atomic_ce,
    is_atomic_class_assertion,
    is_atomic_disjoint_classes,
    is_atomic_equivalent_classes,
    is_atomic_ope,
    is_atomic_property_subsumption,
    is_atomic_subclass_of,
    is_atomic_subsumption,
)


def test_named_class_is_atomic(cls):
    assert is_atomic_ce(cls("A"))


def test_complement_of_named_class_is_atomic(cls):
    assert is_atomic_ce(OWLObjectComplementOf(cls("A")))


def test_singleton_nominal_is_atomic(ind):
    assert is_atomic_ce(OWLObjectOneOf(ind("a")))


def test_complex_expressions_are_not_atomic(cls, obj_prop):
    assert not is_atomic_ce(OWLObjectIntersectionOf([cls("A"), cls("B")]))
    assert not is_atomic_ce(OWLObjectSomeValuesFrom(obj_prop("r"), cls("A")))


def test_named_object_property_is_atomic(obj_prop):
    assert is_atomic_ope(obj_prop("r"))


def test_atomic_subsumption(cls):
    assert is_atomic_subsumption(OWLSubClassOfAxiom(cls("A"), cls("B")))
    assert is_atomic_subclass_of(OWLSubClassOfAxiom(cls("A"), cls("B")))


def test_non_atomic_subsumption(cls, obj_prop):
    axiom = OWLSubClassOfAxiom(cls("A"), OWLObjectSomeValuesFrom(obj_prop("r"), cls("B")))
    assert not is_atomic_subsumption(axiom)
    assert not is_atomic_subclass_of(axiom)


def test_is_atomic_subclass_of_rejects_other_axioms(cls):
    with pytest.raises(ValueError):
        is_atomic_subclass_of(OWLDisjointClassesAxiom([cls("A"), cls("B")]))


def test_atomic_property_subsumption(obj_prop):
    assert is_atomic_property_subsumption(OWLSubObjectPropertyOfAxiom(obj_prop("r"), obj_prop("s")))


def test_atomic_class_assertion(cls, ind):
    assert is_atomic_class_assertion(OWLClassAssertionAxiom(ind("a"), cls("A")))


@pytest.mark.xfail(
    reason="Bug: uses `class_expressions` attribute instead of calling it", strict=True
)
def test_atomic_equivalent_classes(cls):
    assert is_atomic_equivalent_classes(OWLEquivalentClassesAxiom([cls("A"), cls("B")]))


@pytest.mark.xfail(
    reason="Bug: uses `class_expressions` attribute instead of calling it", strict=True
)
def test_atomic_disjoint_classes(cls):
    assert is_atomic_disjoint_classes(OWLDisjointClassesAxiom([cls("A"), cls("B")]))
