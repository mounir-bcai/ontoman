import pytest
from owlapy.owl_axiom import OWLSubClassOfAxiom

from ontoman.functional_parse import FunctionalSyntaxParser


@pytest.mark.jvm
def test_parse_subclass_axiom(cls):
    parser = FunctionalSyntaxParser()
    axiom = parser.parse_axiom("SubClassOf(:A :B)")
    assert axiom == OWLSubClassOfAxiom(cls("A"), cls("B"))


@pytest.mark.jvm
def test_parse_invalid_axiom_raises():
    with pytest.raises(ValueError):
        FunctionalSyntaxParser().parse_axiom("NotAnAxiom(")
