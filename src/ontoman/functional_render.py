"""Module for rendering OWL objects in OWL functional syntax."""

from collections.abc import Callable
from functools import singledispatchmethod

from owlapy import namespaces
from owlapy.class_expression import (
    OWLClass,
    OWLClassExpression,
    OWLDataAllValuesFrom,
    OWLDataExactCardinality,
    OWLDataHasValue,
    OWLDataMaxCardinality,
    OWLDataMinCardinality,
    OWLDataOneOf,
    OWLDataSomeValuesFrom,
    OWLDatatypeRestriction,
    OWLFacetRestriction,
    OWLNaryBooleanClassExpression,
    OWLObjectAllValuesFrom,
    OWLObjectComplementOf,
    OWLObjectExactCardinality,
    OWLObjectHasSelf,
    OWLObjectHasValue,
    OWLObjectIntersectionOf,
    OWLObjectMaxCardinality,
    OWLObjectMinCardinality,
    OWLObjectOneOf,
    OWLObjectSomeValuesFrom,
    OWLObjectUnionOf,
)
from owlapy.iri import IRI
from owlapy.namespaces import Namespaces

# Rendering other axioms
from owlapy.owl_axiom import (
    OWLClassAssertionAxiom,
    OWLDataPropertyAssertionAxiom,
    OWLDataPropertyCharacteristicAxiom,
    OWLDataPropertyDomainAxiom,
    OWLDataPropertyRangeAxiom,
    OWLDifferentIndividualsAxiom,
    OWLDisjointClassesAxiom,
    OWLEquivalentClassesAxiom,
    OWLInverseObjectPropertiesAxiom,
    OWLNaryPropertyAxiom,
    OWLNegativeDataPropertyAssertionAxiom,
    OWLNegativeObjectPropertyAssertionAxiom,
    OWLObjectPropertyAssertionAxiom,
    OWLObjectPropertyCharacteristicAxiom,
    OWLObjectPropertyDomainAxiom,
    OWLObjectPropertyRangeAxiom,
    OWLSameIndividualAxiom,
    OWLSubClassOfAxiom,
    OWLSubDataPropertyOfAxiom,
    OWLSubObjectPropertyOfAxiom,
    OWLSubPropertyChainAxiom,
)
from owlapy.owl_data_ranges import (
    OWLDataComplementOf,
    OWLDataIntersectionOf,
    OWLDataUnionOf,
)
from owlapy.owl_datatype import OWLDatatype
from owlapy.owl_individual import OWLAnonymousIndividual, OWLNamedIndividual
from owlapy.owl_literal import OWLLiteral
from owlapy.owl_object import OWLEntity, OWLObject, OWLObjectRenderer
from owlapy.owl_property import (
    OWLObjectInverseOf,
    OWLPropertyExpression,
)


def _simple_short_form_functional_provider(
    entity: OWLEntity, other_namespaces: list[Namespaces] | None = None
) -> str:
    iri: IRI = entity.iri
    sf = iri.remainder
    if not isinstance(other_namespaces, list):
        if isinstance(other_namespaces, Namespaces):
            other_namespaces = [other_namespaces]
        else:
            raise ValueError(
                f"other_namespaces should be a list of Namespaces, but got {other_namespaces} of type {type(other_namespaces)}"
            )
    if other_namespaces is not None:
        # all_namespaces = namespaces
        all_namespaces = [
            namespaces.XSD,
            namespaces.OWL,
            namespaces.RDFS,
            namespaces.RDF,
        ] + other_namespaces
    else:
        all_namespaces = [
            namespaces.XSD,
            namespaces.OWL,
            namespaces.RDFS,
            namespaces.RDF,
        ]
    for ns in all_namespaces:
        if iri.get_namespace() == ns:
            return "%s:%s" % (ns.prefix, sf)
    else:
        return f"<{iri.as_str()}>"


class SimpleShortFormFunctionalProvider:
    """A simple short form provider for OWL entities that uses the functional syntax.

    Prioritized over the function _simple_short_form_functional_provider, which searches through the namespaces in constant time, this class allows for a more flexible approach to short form rendering by allowing the user to specify additional namespaces and their corresponding prefixes.
    """

    def __init__(self, other_namespaces: list[Namespaces] | None = None):
        self.other_namespaces = other_namespaces
        self.namespace2prefix = {}
        self.prefix2namespace = {}
        if other_namespaces is not None:
            for ns in other_namespaces:
                self.namespace2prefix[ns] = ns.prefix
                self.prefix2namespace[ns.prefix] = ns
        # Add reserved vocabularies
        for namespace in [
            namespaces.XSD,
            namespaces.OWL,
            namespaces.RDFS,
            namespaces.RDF,
        ]:
            self.namespace2prefix[namespace.ns] = namespace.prefix
            self.prefix2namespace[namespace.prefix] = namespace.ns

    def set_prefix(self, prefix: str, namespace: str):
        self.namespace2prefix[namespace] = prefix
        self.prefix2namespace[prefix] = namespace

    def remove_prefix(self, prefix: str):
        if prefix in self.prefix2namespace:
            namespace = self.prefix2namespace[prefix]
            del self.prefix2namespace[prefix]
            del self.namespace2prefix[namespace]

    def __call__(self, entity: OWLEntity) -> str:
        iri: IRI = entity.iri
        sf = iri.remainder
        ns = iri.get_namespace()
        if ns in self.namespace2prefix:
            prefix = self.namespace2prefix[ns]
            return f"{prefix}:{sf}"
        else:
            return f"<{iri.as_str()}>"


class FunctionalOWLSyntaxOWLObjectRenderer(OWLObjectRenderer):
    """Functional Syntax renderer for OWL Objects."""

    __slots__ = "_sfp", "_no_render_thing"

    _sfp: Callable[[OWLEntity], str]

    def __init__(
        self,
        short_form_provider: Callable[[OWLEntity], str] = _simple_short_form_functional_provider,
        no_render_thing: bool = False,
    ):
        """Create a new Functional Syntax renderer.

        Args:
            short_form_provider: custom short form provider
            no_render_thing: disable functional rendering for Thing and Nothing
        """
        self._sfp = short_form_provider
        self._no_render_thing = no_render_thing

    def set_short_form_provider(self, short_form_provider: Callable[[OWLEntity], str]) -> None:
        self._sfp = short_form_provider

    @singledispatchmethod
    def render(self, o: OWLObject) -> str:
        assert isinstance(o, OWLObject), f"Tried to render non-OWLObject {o} of {type(o)}"
        raise NotImplementedError(f"We cannot render {o}\t{type(o)}")

    @render.register
    def _(self, o: OWLClass) -> str:
        if not self._no_render_thing:
            if o.is_owl_nothing():
                return "owl:Nothing"
            if o.is_owl_thing():
                return "owl:Thing"
        return self._sfp(o)

    @render.register
    def _(self, p: OWLPropertyExpression) -> str:
        return self._sfp(p)

    @render.register
    def _(self, i: OWLNamedIndividual) -> str:
        return self._sfp(i)

    @render.register
    def _(self, i: OWLAnonymousIndividual) -> str:
        # Typically written in OWL functional syntax as
        # _:genid-1, _:genid-2, etc. (without the quotes)
        return f"_:{i.node_id!r}"

    @render.register
    def _(self, e: OWLObjectSomeValuesFrom) -> str:
        return "ObjectSomeValuesFrom( %s %s )" % (
            self.render(e.get_property()),
            self._render_nested(e.get_filler()),
        )

    @render.register
    def _(self, e: OWLObjectAllValuesFrom) -> str:
        return "ObjectAllValuesFrom( %s %s )" % (
            self.render(e.get_property()),
            self._render_nested(e.get_filler()),
        )

    @render.register
    def _(self, c: OWLObjectUnionOf) -> str:
        # return (" %s " % _MAN_SYNTAX.OR).join(self._render_operands(c))
        return "ObjectUnionOf( %s )" % (" ".join(self._render_operands(c)))

    @render.register
    def _(self, c: OWLObjectIntersectionOf) -> str:
        # return (" %s " % _MAN_SYNTAX.AND).join(self._render_operands(c))
        return "ObjectIntersectionOf( %s )" % (" ".join(self._render_operands(c)))

    @render.register
    def _(self, n: OWLObjectComplementOf) -> str:
        # return "%s %s" % (_MAN_SYNTAX.NOT, self._render_nested(n.get_operand()))
        return "ObjectComplementOf( %s )" % (self._render_nested(n.get_operand()))

    @render.register
    def _(self, p: OWLObjectInverseOf) -> str:
        # return "%s %s" % (
        #     _MAN_SYNTAX.INVERSE,
        #     self.render(p.get_named_property()),
        # )
        return "ObjectInverseOf( %s )" % self.render(p.get_named_property())

    @render.register
    def _(self, r: OWLObjectMinCardinality) -> str:
        return "ObjectMinCardinality( %s %s %s )" % (
            r.get_cardinality(),
            self.render(r.get_property()),
            self._render_nested(r.get_filler()),
        )

    @render.register
    def _(self, r: OWLObjectExactCardinality) -> str:
        return "ObjectExactCardinality( %s %s %s )" % (
            r.get_cardinality(),
            self.render(r.get_property()),
            self._render_nested(r.get_filler()),
        )

    @render.register
    def _(self, r: OWLObjectMaxCardinality) -> str:
        return "ObjectMaxCardinality( %s %s %s )" % (
            r.get_cardinality(),
            self.render(r.get_property()),
            self._render_nested(r.get_filler()),
        )

    @render.register
    def _(self, r: OWLObjectHasSelf) -> str:
        return "ObjectHasSelf( %s )" % self.render(r.get_property())

    @render.register
    def _(self, r: OWLObjectHasValue):
        return "ObjectHasValue( %s %s )" % (
            self.render(r.get_property()),
            self.render(r.get_filler()),
        )

    @render.register
    def _(self, r: OWLObjectOneOf):
        return "ObjectOneOf( %s )" % " ".join(self.render(_) for _ in r.individuals())

    @render.register
    def _(self, e: OWLDataSomeValuesFrom) -> str:
        return "DataSomeValuesFrom( %s %s )" % (
            self.render(e.get_property()),
            self._render_nested(e.get_filler()),
        )

    @render.register
    def _(self, e: OWLDataAllValuesFrom) -> str:
        return "DataAllValuesFrom( %s %s )" % (
            self.render(e.get_property()),
            self._render_nested(e.get_filler()),
        )

    @render.register
    def _(self, r: OWLFacetRestriction):
        return "%s %s" % (
            self.render(r.get_facet().iri),
            # r.get_facet_value().get_literal(),
            self.render(r.get_facet_value()),
        )

    @render.register
    def _(self, r: OWLDatatypeRestriction):
        s = [self.render(_) for _ in r.get_facet_restrictions()]
        return "DatatypeRestriction( %s %s )" % (
            self.render(r.get_datatype()),
            " ".join(s),
        )

    @render.register
    def _(self, r: OWLDataHasValue):
        return "DataHasValue( %s %s )" % (
            self.render(r.get_property()),
            self.render(r.get_filler()),
        )

    @render.register
    def _(self, r: OWLDataMinCardinality) -> str:
        return "DataMinCardinality( %s %s %s )" % (
            r.get_cardinality(),
            self.render(r.get_property()),
            self._render_nested(r.get_filler()),
        )

    @render.register
    def _(self, r: OWLDataExactCardinality) -> str:
        return "DataExactCardinality( %s %s %s )" % (
            r.get_cardinality(),
            self.render(r.get_property()),
            self._render_nested(r.get_filler()),
        )

    @render.register
    def _(self, r: OWLDataMaxCardinality) -> str:
        return "DataMaxCardinality( %s %s %s )" % (
            r.get_cardinality(),
            self.render(r.get_property()),
            self._render_nested(r.get_filler()),
        )

    @render.register
    def _(self, r: OWLDataOneOf):
        return "DataOneOf( %s )" % " ".join(self.render(_) for _ in r.values())

    # TODO
    # @render.register
    # def _(self, r: OWLObjectPropertyChain):
    #     return (" %s " % _MAN_SYNTAX.COMP).join(self.render(_) for _ in r.property_chain())

    @render.register
    def _(self, n: OWLDataComplementOf) -> str:
        return "DataComplementOf( %s )" % (self._render_nested(n.get_data_range()),)

    @render.register
    def _(self, c: OWLDataUnionOf) -> str:
        return "DataUnionOf( %s )" % " ".join(self._render_operands(c))

    @render.register
    def _(self, c: OWLDataIntersectionOf) -> str:
        return "DataIntersectionOf( %s )" % " ".join(self._render_operands(c))

    @render.register
    def _(self, t: OWLDatatype):
        return self._sfp(t)

    @render.register
    def _(self, t: OWLLiteral) -> str:
        return render_literal(t)

    @render.register
    def _(self, equiv: OWLEquivalentClassesAxiom) -> str:
        return "EquivalentClasses( %s )" % " ".join([self.render(i) for i in equiv])

    @render.register
    def _(self, axiom: OWLDisjointClassesAxiom) -> str:
        return "DisjointClasses( %s )" % " ".join(
            [self.render(i) for i in axiom.class_expressions()]
        )

    @render.register
    def _(self, equiv: OWLSubClassOfAxiom) -> str:
        return "SubClassOf( %s %s )" % (
            self.render(equiv.sub_class),
            self.render(equiv.super_class),
        )

    @render.register
    def _(self, axiom: OWLObjectPropertyRangeAxiom) -> str:
        return f"ObjectPropertyRange( {self.render(axiom.prop)} {self.render(axiom.range)} )"

    @render.register
    def _(self, axiom: OWLObjectPropertyDomainAxiom) -> str:
        return (
            f"ObjectPropertyDomain( {self.render(axiom.prop)} {self.render(axiom.get_domain())} )"
        )

    def _render_operands(self, c: OWLNaryBooleanClassExpression) -> list[str]:
        return [self._render_nested(_) for _ in c.operands()]

    def _render_nested(self, c: OWLClassExpression) -> str:
        # if (
        #     isinstance(c, OWLBooleanClassExpression)
        #     or isinstance(c, OWLRestriction)
        #     or isinstance(c, OWLNaryDataRange)
        # ):
        #     return "(%s)" % self.render(c)
        # else:
        #     return self.render(c)
        return self.render(c)

    # OWLNaryPropertyAxiom
    @render.register
    def _(self, axiom: OWLNaryPropertyAxiom) -> str:
        axiom_type = type(axiom).__name__
        # it starts with OWL and ends with Axiom, so we can extract the middle part
        if not axiom_type.startswith("OWL") or not axiom_type.endswith("Axiom"):
            raise ValueError(f"Unexpected axiom type {axiom_type}")
        operator = axiom_type[len("OWL") : -len("Axiom")]

        return "%s( %s )" % (
            operator,
            " ".join(self.render(p) for p in axiom.properties()),
        )

    # OWLObjectPropertyCharacteristicAxiom
    @render.register
    def _(self, axiom: OWLObjectPropertyCharacteristicAxiom) -> str:
        axiom_type = type(axiom).__name__
        # it starts with OWL and ends with Axiom, so we can extract the middle part
        if not axiom_type.startswith("OWL") or not axiom_type.endswith("Axiom"):
            raise ValueError(f"Unexpected axiom type {axiom_type}")
        operator = axiom_type[len("OWL") : -len("Axiom")]

        return "%s( %s )" % (
            operator,
            self.render(axiom.get_property()),
        )

    @render.register
    def _(self, axiom: OWLDataPropertyCharacteristicAxiom) -> str:
        axiom_type = type(axiom).__name__
        # it starts with OWL and ends with Axiom, so we can extract the middle part
        if not axiom_type.startswith("OWL") or not axiom_type.endswith("Axiom"):
            raise ValueError(f"Unexpected axiom type {axiom_type}")
        operator = axiom_type[len("OWL") : -len("Axiom")]

        return "%s( %s )" % (
            operator,
            self.render(axiom.get_property()),
        )

    @render.register
    def _(self, axiom: OWLSubObjectPropertyOfAxiom) -> str:
        return "SubObjectPropertyOf( %s %s )" % (
            self.render(axiom.get_sub_property()),
            self.render(axiom.get_super_property()),
        )

    @render.register
    def _(self, axiom: OWLSubDataPropertyOfAxiom) -> str:
        return "SubDataPropertyOf( %s %s )" % (
            self.render(axiom.get_sub_property()),
            self.render(axiom.get_super_property()),
        )

    @render.register
    def _(self, axiom: OWLSubPropertyChainAxiom) -> str:
        # Get the chain
        chain_str = "ObjectPropertyChain( %s )" % " ".join(
            self.render(p) for p in axiom.get_property_chain()
        )
        return "SubObjectPropertyOf( %s %s )" % (
            chain_str,
            self.render(axiom.get_super_property()),
        )

    # InverseObjectProperties
    @render.register
    def _(self, axiom: OWLInverseObjectPropertiesAxiom) -> str:
        return "InverseObjectProperties( %s %s )" % (
            self.render(axiom.get_first_property()),
            self.render(axiom.get_second_property()),
        )

    # Domain and range axioms
    @render.register
    def _(self, axiom: OWLDataPropertyDomainAxiom) -> str:
        return "DataPropertyDomain( %s %s )" % (
            self.render(axiom.get_property()),
            self.render(axiom.get_domain()),
        )

    @render.register
    def _(self, axiom: OWLDataPropertyRangeAxiom) -> str:
        return "DataPropertyRange( %s %s )" % (
            self.render(axiom.get_property()),
            self.render(axiom.get_range()),
        )

    @render.register
    def _(self, axiom: OWLObjectPropertyDomainAxiom) -> str:
        return "ObjectPropertyDomain( %s %s )" % (
            self.render(axiom.get_property()),
            self.render(axiom.get_domain()),
        )

    @render.register
    def _(self, axiom: OWLObjectPropertyRangeAxiom) -> str:
        return "ObjectPropertyRange( %s %s )" % (
            self.render(axiom.get_property()),
            self.render(axiom.get_range()),
        )

    # Assertion axioms
    @render.register
    def _(self, axiom: OWLClassAssertionAxiom) -> str:
        return "ClassAssertion( %s %s )" % (
            self.render(axiom.get_class_expression()),
            self.render(axiom.get_individual()),
        )

    @render.register
    def _(self, axiom: OWLObjectPropertyAssertionAxiom) -> str:
        return "ObjectPropertyAssertion( %s %s %s )" % (
            self.render(axiom.get_property()),
            self.render(axiom.get_subject()),
            self.render(axiom.get_object()),
        )

    @render.register
    def _(self, axiom: OWLDataPropertyAssertionAxiom) -> str:
        return "DataPropertyAssertion( %s %s %s )" % (
            self.render(axiom.get_property()),
            self.render(axiom.get_subject()),
            self.render(axiom.get_object()),
        )

    @render.register
    def _(self, axiom: OWLNegativeObjectPropertyAssertionAxiom) -> str:
        return "NegativeObjectPropertyAssertion( %s %s %s )" % (
            self.render(axiom.get_property()),
            self.render(axiom.get_subject()),
            self.render(axiom.get_object()),
        )

    @render.register
    def _(self, axiom: OWLNegativeDataPropertyAssertionAxiom) -> str:
        return "NegativeDataPropertyAssertion( %s %s %s )" % (
            self.render(axiom.get_property()),
            self.render(axiom.get_subject()),
            self.render(axiom.get_object()),
        )

    @render.register
    def _(self, axiom: OWLDifferentIndividualsAxiom) -> str:
        return "DifferentIndividuals( %s )" % (
            " ".join(self.render(i) for i in axiom.individuals())
        )

    @render.register
    def _(self, axiom: OWLSameIndividualAxiom) -> str:
        return "SameIndividual( %s )" % (" ".join(self.render(i) for i in axiom.individuals()))


COMMON_PREFIXES = {
    "http://www.w3.org/2001/XMLSchema#": namespaces.XSD.prefix,
    "http://www.w3.org/2002/07/owl#": namespaces.OWL.prefix,
    "http://www.w3.org/2000/01/rdf-schema#": namespaces.RDFS.prefix,
    "http://www.w3.org/1999/02/22-rdf-syntax-ns#": namespaces.RDF.prefix,
}


def render_literal(literal: OWLLiteral) -> str:
    if literal.is_string():
        return f'"{literal.get_literal()}"^^xsd:string'
    elif literal.is_boolean():
        return f'"{literal.get_literal().lower()}"^^xsd:boolean'
    elif literal.is_integer():
        return f'"{literal.get_literal()}"^^xsd:integer'
    elif literal.is_decimal():
        return f'"{literal.get_literal()}"^^xsd:decimal'
    elif literal.is_float():
        return f'"{literal.get_literal()}"^^xsd:float'
    elif literal.is_double():
        return f'"{literal.get_literal()}"^^xsd:double'

    datatype = literal.get_datatype()
    datatype_uri = datatype.iri
    datatype_namespace = datatype_uri.get_namespace()
    datatype_local_name = datatype_uri.get_remainder()

    if datatype_namespace == "http://www.w3.org/2001/XMLSchema#":
        if datatype_local_name in ["integer", "decimal", "float", "double"]:
            # These cases should have been verified above
            raise ValueError(f"Unexpected numeric literal with datatype {datatype_uri}")
        else:
            prefix = COMMON_PREFIXES.get(datatype_namespace, None)
            return f'"{literal.get_literal()}"^^{prefix}:{datatype_local_name}'
    else:
        prefix = COMMON_PREFIXES.get(datatype_namespace, None)
        if prefix is None:
            return f'"{literal.get_literal()}"^^<{datatype_namespace}{datatype_local_name}>'
        return f'"{literal.get_literal()}"^^{prefix}:{datatype_local_name}'
