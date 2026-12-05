from owlapy.owl_literal import OWLLiteral

from ontoman.functional_render import render_literal


def test_render_string_literal():
    assert render_literal(OWLLiteral("hello")) == '"hello"^^xsd:string'


def test_render_integer_literal():
    assert render_literal(OWLLiteral(42)) == '"42"^^xsd:integer'


def test_render_boolean_literal():
    assert render_literal(OWLLiteral(True)) == '"true"^^xsd:boolean'
