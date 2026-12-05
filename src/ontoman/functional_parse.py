from owlapy.owl_axiom import OWLAxiom
from owlapy.owl_ontology import SyncOntology


class FunctionalSyntaxParser:
    def __init__(
        self,
        default_ns: str = "http://example.com/ontology#",
        namespaces: dict[str, str] | None = None,
    ):
        from owlapy.owlapi_mapper import OWLAPIMapper

        self.mapper = OWLAPIMapper()
        self.default_ns = default_ns
        self.namespaces = namespaces if namespaces is not None else {}
        if self.default_ns is not None:
            self.namespaces[""] = self.default_ns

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
        #         if not self.default_ns is None:
        #             template = f"""Prefix(:=<{self.default_ns}>)
        # {template}"""
        # Add other namespaces
        prefix_header = []
        for prefix, ns in self.namespaces.items():
            prefix_header.append(f"Prefix({prefix}:=<{ns}>)")
        prefix_header_str = "\n".join(prefix_header)
        template = f"{prefix_header_str}\n{template}"

        axiom_strs_joined = "\n".join(axiom_strs)
        ontology_str = template.format(axioms_str=axiom_strs_joined)
        # print(ontology_str)

        # Important: ignore EOFException
        # See: https://github.com/owlcs/owlapi/issues/813

        j_document_source = StringDocumentSource(ontology_str)
        ontology = SyncOntology("test_ontology.owl", load=False)
        j_ontology = ontology.owlapi_ontology
        j_parser = OWLFunctionalSyntaxOWLParser()
        config = OWLOntologyLoaderConfiguration()
        config = config.setLoadAnnotationAxioms(False)
        j_parser.parse(j_document_source, j_ontology, config)
        j_axioms = j_ontology.axioms()
        axioms = list(self.mapper.map_(j_axioms))

        # Clean up
        del ontology
        return axioms

    def parse_axiom(self, axiom_str: str) -> OWLAxiom:
        try:
            axioms = self.parse_axioms([axiom_str])
        except Exception as e:
            print(f"[ERROR] Failed to parse axiom {axiom_str}. Error:\n{e}")
            raise ValueError(f"Failed to parse axiom {axiom_str}. Error:\n{e}")
        if len(axioms) != 1:
            raise ValueError(
                f"Expected exactly one axiom to be parsed, but got {len(axioms)}. Axioms: {axioms}"
            )
        return axioms[0]
