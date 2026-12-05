"""Monkey patching for the owlapy library to add missing imports and fix issues."""

from owlapy.class_expression import OWLClassExpression
from owlapy.owl_individual import OWLNamedIndividual
from owlapy.owl_ontology import SyncOntology
from owlapy.owl_reasoner import SyncReasoner


def get_types(
    ontology: SyncOntology,
    individual: OWLNamedIndividual,
    reasoner: SyncReasoner,
    direct=False,
) -> set[OWLClassExpression]:
    """
    Get the types of an individual using the reasoner.
    """
    # Use the reasoner to get the types of the individual
    j_reasoner = reasoner._owlapi_reasoner
    j_ind = ontology.mapper.map_(individual)
    if direct:
        j_types = j_reasoner.getTypes(j_ind, True)
    else:
        j_types = j_reasoner.getTypes(j_ind, False)

    # Map the Java types back to OWLClassExpression
    types = set()
    for j_type in j_types:
        types.add(ontology.mapper.map_(j_type))
    return types
