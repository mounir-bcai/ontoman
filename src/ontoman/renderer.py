# Supplementing the capabilities of the renderer in owlapy.
import logging
import types
from collections.abc import Callable
from functools import singledispatchmethod

import rdflib
from owlapy import namespaces
from owlapy.iri import IRI
from owlapy.owl_axiom import (
    OWLAsymmetricObjectPropertyAxiom,
    OWLAxiom,
    OWLDataPropertyDomainAxiom,
    OWLDataPropertyRangeAxiom,
    OWLDisjointClassesAxiom,
    OWLEquivalentClassesAxiom,
    OWLEquivalentObjectPropertiesAxiom,
    OWLFunctionalDataPropertyAxiom,
    OWLFunctionalObjectPropertyAxiom,
    OWLInverseFunctionalObjectPropertyAxiom,
    OWLInverseObjectPropertiesAxiom,
    OWLIrreflexiveObjectPropertyAxiom,
    OWLReflexiveObjectPropertyAxiom,
    OWLSubObjectPropertyOfAxiom,
    OWLSubPropertyAxiom,
    OWLSubPropertyChainAxiom,
    OWLSymmetricObjectPropertyAxiom,
    OWLTransitiveObjectPropertyAxiom,
)
from owlapy.owl_object import OWLEntity, OWLObject
from owlapy.owl_ontology import SyncOntology
from owlapy.render import (
    _MAN_SYNTAX,
    ManchesterOWLSyntaxOWLObjectRenderer,
    OWLObjectRenderer,
    _simple_short_form_provider,
)

_MAN_SYNTAX_OTHER = types.SimpleNamespace(
    SUBPROPERTY_OF="SubPropertyOf",
    FUNCTIONAL="Functional",
    INVERSE_FUNCTIONAL="InverseFunctional",
    INVERSE_OF="InverseOf",
    ASYMMETRIC="Asymmetric",
    SYMMETRIC="Symmetric",
    IRREFLEXIVE="Irreflexive",
    REFLEXIVE="Reflexive",
    TRANSITIVE="Transitive",
    DISJOINT_CLASSES="DisjointClasses",
    EQUIVALENT_CLASSES="EquivalentClasses",
    EQUIVALENT_OBJECT_PROPERTIES="EquivalentObjectProperties",
    COMP="o",
)
_MAN_SYNTAX_OTHER.INVERSE_PROPERTIES = "InverseProperties"


# def _label_provider(e: OWLEntity) -> str:
#     iri: IRI = e.iri
#     sf = iri.remainder
#     for ns in [namespaces.XSD, namespaces.OWL, namespaces.RDFS, namespaces.RDF]:
#         if iri.get_namespace() == ns:
#             return "%s:%s" % (ns.prefix, sf)
#     else:
#         return sf


class LabelProvider:
    def __init__(
        self,
        ontology_graph: rdflib.Graph,
        default_label_annotation_props_iri: list[str] = None,
        default_description_annotation_props_iri: list[str] = None,
        default_language_tag: str = None,
    ):
        self.ontology_graph = ontology_graph
        self.default_label_annotation_prop_iri = default_label_annotation_props_iri
        self.default_description_annotation_prop_iri = default_description_annotation_props_iri
        self.default_language_tag = default_language_tag

    def get_label(self, entity_iri: str, language_tag: str = None) -> str | None:
        if self.default_label_annotation_prop_iri is not None:
            relations = self.default_label_annotation_prop_iri
        else:
            relations = [
                "http://www.w3.org/2004/02/skos/core#prefLabel",
                "http://www.w3.org/2000/01/rdf-schema#label",
            ]
        for label_relation_iri in relations:
            label_relation = rdflib.URIRef(label_relation_iri)
            entity_uri = rdflib.URIRef(entity_iri)
            for _, _, label in self.ontology_graph.triples((entity_uri, label_relation, None)):
                if language_tag is None or label.language == language_tag:
                    return str(label)
        return None

    def make_label_provider(self):
        def label_provider(e: OWLEntity) -> str:
            iri: IRI = e.iri
            sf = iri.remainder
            for ns in [
                namespaces.XSD,
                namespaces.OWL,
                namespaces.RDFS,
                namespaces.RDF,
            ]:
                if iri.get_namespace() == ns:
                    return "%s:%s" % (ns.prefix, sf)
            entity_iri = iri.get_namespace() + iri.get_remainder()
            label = self.get_label(entity_iri, self.default_language_tag)
            if label is not None:
                return f'"{label}"'
            else:
                return sf

        return label_provider

    def __call__(self, e: OWLEntity) -> str:
        iri: IRI = e.iri
        sf = iri.remainder
        for ns in [
            namespaces.XSD,
            namespaces.OWL,
            namespaces.RDFS,
            namespaces.RDF,
        ]:
            if iri.get_namespace() == ns:
                return "%s:%s" % (ns.prefix, sf)
        entity_iri = iri.get_namespace() + iri.get_remainder()
        label = self.get_label(entity_iri, self.default_language_tag)
        if label is not None:
            return f'"{label}"'
        else:
            return sf


def _fallback_provider(o: OWLObject) -> str:
    if isinstance(o, OWLAxiom):
        # Get the raw representation of the axiom
        return str(o)
    else:
        raise ValueError(f"Cannot render object of type {type(o)} with fallback provider.")


class OWL2FunctionalRenderer(OWLObjectRenderer):
    """Functional Syntax renderer for OWL Objects."""

    __slots__ = "_sfp", "_no_render_thing"

    _sfp: Callable[[OWLEntity], str]

    def __init__(
        self,
        short_form_provider: Callable[[OWLEntity], str] = _simple_short_form_provider,
        no_render_thing: bool = False,
    ):
        """Create a new Functional Syntax renderer.

        Args:
            short_form_provider: custom short form provider
            no_render_thing: disable functional rendering for Thing and Nothing
        """
        self._sfp = short_form_provider
        self._no_render_thing = no_render_thing
        from owlapy.owlapi_mapper import OWLAPIMapper

        self.mapper = OWLAPIMapper()

    def set_short_form_provider(self, short_form_provider: Callable[[OWLEntity], str]) -> None:
        self._sfp = short_form_provider

    @singledispatchmethod
    def render(self, o: OWLObject) -> str:
        assert isinstance(o, OWLObject), f"Tried to render non-OWLObject {o} of {type(o)}"
        # raise NotImplementedError(f"We cannot render {o}\t{type(o)}")
        return str(self.mapper.map_(o))

    # @render.register
    # def _(self, c: OWLAxiom) -> str:
    #     # For now: just fully render it with java
    #     return str(self.mapper.map_(c))


class FunctionalSyntaxParser:
    def __init__(
        self,
        default_ns: str = "http://example.com/ontology#",
    ):
        from owlapy.owlapi_mapper import OWLAPIMapper

        self.mapper = OWLAPIMapper()
        self.default_ns = default_ns

    def parse_axioms(self, axiom_strs: list[str]) -> list[OWLAxiom]:
        # Assume JVM is on
        from org.semanticweb.owlapi.functional.parser import (
            OWLFunctionalSyntaxOWLParser,
        )
        from org.semanticweb.owlapi.io import StringDocumentSource
        from org.semanticweb.owlapi.model import OWLOntologyLoaderConfiguration

        template = """Prefix(xsd:=<http://www.w3.org/2001/XMLSchema#>)
Prefix(owl:=<http://www.w3.org/2002/07/owl#>)
Ontology(<http://example.com/temp>
 {axioms_str}
)
"""
        if self.default_ns is not None:
            template = f"""Prefix(:=<{self.default_ns}>)
{template}"""

        axiom_strs_joined = "\n".join(axiom_strs)
        ontology_str = template.format(axioms_str=axiom_strs_joined)
        print(ontology_str)
        j_document_source = StringDocumentSource(ontology_str)
        ontology = SyncOntology("test_ontology.owl", load=False)
        j_ontology = ontology.owlapi_ontology
        j_parser = OWLFunctionalSyntaxOWLParser()
        config = OWLOntologyLoaderConfiguration()
        config = config.setLoadAnnotationAxioms(False)
        j_parser.parse(j_document_source, j_ontology, config)
        j_axioms = j_ontology.axioms()
        print("Found axioms in ontology.")
        axioms = list(self.mapper.map_(j_axioms))

        # Clean up
        del ontology
        return axioms

    def parse_axiom(self, axiom_str: str) -> OWLAxiom:
        return self.parse_axioms([axiom_str])[0]


class OWL2ManRenderer(ManchesterOWLSyntaxOWLObjectRenderer):
    def __init__(
        self,
        short_form_provider: Callable[[OWLEntity], str] = _simple_short_form_provider,
        fallback_label_provider: LabelProvider | None = _fallback_provider,
    ):
        super().__init__(short_form_provider=short_form_provider)
        self.fallback_label_provider = fallback_label_provider

    @singledispatchmethod
    def render(self, o: OWLObject) -> str:
        if self.fallback_label_provider is None:
            return super().render(o)
        # Otherwise do the rendering on the entire axiom
        if isinstance(o, OWLAxiom):
            # Try catch here
            try:
                return super().render(o)
            except Exception as e:
                # print(
                #     f"Failed to render axiom with Manchester syntax: {o}. Error: {str(e)}"
                # )
                logging.warning(
                    f"Failed to render axiom with Manchester syntax: {o}. Error: {str(e)}"
                )
                return self.fallback_label_provider(o)
        else:
            # No try catch here, we want to fail if we cannot render non-axiom objects
            return super().render(o)

    @render.register
    def _(self, c: OWLSubObjectPropertyOfAxiom) -> str:
        return f"{self.render(c.get_sub_property())} {_MAN_SYNTAX_OTHER.SUBPROPERTY_OF} {self.render(c.get_super_property())}"

    @render.register
    def _(self, c: OWLDataPropertyDomainAxiom) -> str:
        return f"{self.render(c.get_property())} {_MAN_SYNTAX.DOMAIN} {self.render(c.get_domain())}"

    @render.register
    def _(self, c: OWLSubPropertyAxiom) -> str:
        return f"{self.render(c.get_sub_property())} {_MAN_SYNTAX_OTHER.SUBPROPERTY_OF} {self.render(c.get_super_property())}"

    @render.register
    def _(self, c: OWLSubPropertyChainAxiom) -> str:
        return " ".join(
            [
                f" {_MAN_SYNTAX_OTHER.COMP} ".join(
                    [self.render(prop) for prop in c.get_property_chain()]
                ),
                _MAN_SYNTAX_OTHER.SUBPROPERTY_OF,
                self.render(c.get_super_property()),
            ]
        )

    @render.register
    def _(self, c: OWLDataPropertyRangeAxiom) -> str:
        return f"{self.render(c.get_property())} {_MAN_SYNTAX.RANGE} {self.render(c.get_range())}"

    @render.register
    def _(self, c: OWLInverseObjectPropertiesAxiom) -> str:
        return f"{self.render(c.get_first_property())} {_MAN_SYNTAX_OTHER.INVERSE_OF} {self.render(c.get_second_property())}"

    @render.register
    def _(self, c: OWLFunctionalObjectPropertyAxiom) -> str:
        return f"{_MAN_SYNTAX_OTHER.FUNCTIONAL}: {self.render(c.get_property())}"

    @render.register
    def _(self, c: OWLInverseFunctionalObjectPropertyAxiom) -> str:
        return f"{_MAN_SYNTAX_OTHER.INVERSE_FUNCTIONAL}: {self.render(c.get_property())}"

    @render.register
    def _(self, c: OWLFunctionalDataPropertyAxiom) -> str:
        return f"{_MAN_SYNTAX_OTHER.FUNCTIONAL}: {self.render(c.get_property())}"

    @render.register
    def _(self, c: OWLAsymmetricObjectPropertyAxiom) -> str:
        return f"{_MAN_SYNTAX_OTHER.ASYMMETRIC}: {self.render(c.get_property())}"

    @render.register
    def _(self, c: OWLSymmetricObjectPropertyAxiom) -> str:
        return f"{_MAN_SYNTAX_OTHER.SYMMETRIC}: {self.render(c.get_property())}"

    @render.register
    def _(self, c: OWLIrreflexiveObjectPropertyAxiom) -> str:
        return f"{_MAN_SYNTAX_OTHER.IRREFLEXIVE}: {self.render(c.get_property())}"

    @render.register
    def _(self, c: OWLReflexiveObjectPropertyAxiom) -> str:
        return f"{_MAN_SYNTAX_OTHER.REFLEXIVE}: {self.render(c.get_property())}"

    @render.register
    def _(self, c: OWLTransitiveObjectPropertyAxiom) -> str:
        return f"{_MAN_SYNTAX_OTHER.TRANSITIVE}: {self.render(c.get_property())}"

    @render.register
    def _(self, c: OWLDisjointClassesAxiom) -> str:
        return f"{_MAN_SYNTAX_OTHER.DISJOINT_CLASSES}: {', '.join(self.render(cls) for cls in c.class_expressions())}"

    @render.register
    def _(self, c: OWLEquivalentClassesAxiom) -> str:
        return f"{_MAN_SYNTAX_OTHER.EQUIVALENT_CLASSES}: {', '.join(self.render(cls) for cls in c.class_expressions())}"

    @render.register
    def _(self, c: OWLEquivalentObjectPropertiesAxiom) -> str:
        return f"{_MAN_SYNTAX_OTHER.EQUIVALENT_OBJECT_PROPERTIES}: {', '.join(self.render(cls) for cls in c.properties())}"
