from owlapy.class_expression import (
    OWLClass,
    OWLClassExpression,
    OWLObjectComplementOf,
    OWLObjectOneOf,
)
from owlapy.owl_axiom import (
    OWLAxiom,
    OWLClassAssertionAxiom,
    OWLDisjointClassesAxiom,
    OWLDisjointDataPropertiesAxiom,
    OWLDisjointObjectPropertiesAxiom,
    OWLEquivalentClassesAxiom,
    OWLEquivalentDataPropertiesAxiom,
    OWLEquivalentObjectPropertiesAxiom,
    OWLObjectPropertyAssertionAxiom,
    OWLObjectPropertyDomainAxiom,
    OWLObjectPropertyRangeAxiom,
    OWLPropertyDomainAxiom,
    OWLSubClassOfAxiom,
    OWLSubDataPropertyOfAxiom,
    OWLSubObjectPropertyOfAxiom,
)
from owlapy.owl_hierarchy import (
    OWLBottomDataProperty,
    OWLBottomObjectProperty,
    OWLNothing,
    OWLThing,
    OWLTopDataProperty,
    OWLTopObjectProperty,
)
from owlapy.owl_individual import OWLNamedIndividual
from owlapy.owl_ontology import SyncOntology
from owlapy.owl_property import (
    OWLDataProperty,
    OWLDataPropertyExpression,
    OWLObjectProperty,
    OWLObjectPropertyExpression,
)


def extract_taxonomy(ontology: SyncOntology) -> SyncOntology:
    """Extract the taxonomy from the given ontology.

    The taxonomy consists of only:

    - Atomic subclass axioms (A ⊑ B where A and B are atomic concepts)
    - Atomic class assertions (A(a) where A is an atomic concept and a is an individual)
    - Atomic equivalent classes axioms (A ≡ B where A and B are atomic concepts)
    - Atomic disjoint classes axioms (A ⊓ B ⊑ ⊥ where A and B are atomic concepts)

    The extracted taxonomy will be a new ontology that only contains the above axioms, and the classes and individuals that appear in those axioms.

    Args:
        ontology (SyncOntology): The input ontology.

    Returns:
        SyncOntology: The extracted taxonomy ontology.
    """
    taxonomy_ontology = SyncOntology(ontology.path, load=False)
    for axiom in ontology.get_tbox_axioms():
        if is_atomic_subsumption(axiom):
            taxonomy_ontology.add_axiom(axiom)
        elif isinstance(axiom, OWLEquivalentClassesAxiom):
            # Decompose to pairwise
            pairwise_axioms = axiom.as_pairwise_axioms()
            for pairwise_axiom in pairwise_axioms:
                if is_atomic_equivalent_classes(pairwise_axiom):
                    taxonomy_ontology.add_axiom(pairwise_axiom)
        elif isinstance(axiom, OWLDisjointClassesAxiom):
            # Decompose to pairwise
            pairwise_axioms = axiom.as_pairwise_axioms()
            for pairwise_axiom in pairwise_axioms:
                if is_atomic_disjoint_classes(pairwise_axiom):
                    taxonomy_ontology.add_axiom(pairwise_axiom)
    for axiom in ontology.get_rbox_axioms():
        if isinstance(axiom, OWLSubObjectPropertyOfAxiom):
            if is_atomic_property_subsumption(axiom):
                taxonomy_ontology.add_axiom(axiom)
        elif isinstance(axiom, OWLSubDataPropertyOfAxiom):
            if is_atomic_property_subsumption(axiom):
                taxonomy_ontology.add_axiom(axiom)
    for axiom in ontology.get_abox_axioms():
        if is_atomic_class_assertion(axiom):
            taxonomy_ontology.add_axiom(axiom)
    return taxonomy_ontology


def extract_schema(ontology: SyncOntology) -> SyncOntology:
    """Extract the schema from the given ontology.

    The schema consists of only:

    - Atomic subclass axioms (A ⊑ B where A and B are atomic concepts)
    - Atomic class assertions (A(a) where A is an atomic concept and a is an individual)
    - Atomic equivalent classes axioms (A ≡ B where A and B are atomic concepts)
    - Atomic disjoint classes axioms (A ⊓ B ⊑ ⊥ where A and B are atomic concepts)
    - Domain and range axioms for object properties (e.g., ∃R.⊤ ⊑ C for domain, ⊤ ⊑ ∀R.C for range, where R is an atomic object property and C is an atomic concept)

    The extracted schema will be a new ontology that only contains the above axioms, and the classes and individuals that appear in those axioms.

    Args:
        ontology (SyncOntology): The input ontology.

    Returns:
        SyncOntology: The extracted taxonomy ontology.
    """
    taxonomy_ontology = SyncOntology(ontology.path, load=False)
    for axiom in ontology.get_tbox_axioms():
        if is_atomic_subsumption(axiom):
            taxonomy_ontology.add_axiom(axiom)
        elif isinstance(axiom, OWLEquivalentClassesAxiom):
            # Decompose to pairwise
            pairwise_axioms = axiom.as_pairwise_axioms()
            for pairwise_axiom in pairwise_axioms:
                if is_atomic_equivalent_classes(pairwise_axiom):
                    taxonomy_ontology.add_axiom(pairwise_axiom)
        elif isinstance(axiom, OWLDisjointClassesAxiom):
            # Decompose to pairwise
            pairwise_axioms = axiom.as_pairwise_axioms()
            for pairwise_axiom in pairwise_axioms:
                if is_atomic_disjoint_classes(pairwise_axiom):
                    taxonomy_ontology.add_axiom(pairwise_axiom)
        elif isinstance(axiom, OWLObjectPropertyDomainAxiom):
            if is_atomic_ope(axiom.get_property()) and is_atomic_ce(axiom.get_domain()):
                taxonomy_ontology.add_axiom(axiom)
        elif isinstance(axiom, OWLObjectPropertyRangeAxiom):
            if is_atomic_ope(axiom.get_property()) and is_atomic_ce(axiom.get_range()):
                taxonomy_ontology.add_axiom(axiom)
    for axiom in ontology.get_rbox_axioms():
        if isinstance(axiom, OWLSubObjectPropertyOfAxiom):
            if is_atomic_property_subsumption(axiom):
                taxonomy_ontology.add_axiom(axiom)
        elif isinstance(axiom, OWLSubDataPropertyOfAxiom):
            if is_atomic_property_subsumption(axiom):
                taxonomy_ontology.add_axiom(axiom)
    for axiom in ontology.get_abox_axioms():
        if is_atomic_class_assertion(axiom):
            taxonomy_ontology.add_axiom(axiom)
    return taxonomy_ontology


def is_tautology_simple(owl_axiom: OWLAxiom) -> bool:
    """Check if the given OWL axiom is a tautology.

    Uses only simple patterns rather than the rigorous check (empty ontology => axiom).
    """
    if isinstance(owl_axiom, OWLSubClassOfAxiom):
        # A subclass of itself is a tautology
        if owl_axiom.get_sub_class() == owl_axiom.get_super_class():
            return True
        # Every class is a subclass of owl:Thing
        if owl_axiom.get_super_class() == OWLThing:
            return True
        # owl:Nothing is a subclass of every class
        if owl_axiom.get_sub_class() == OWLNothing:
            return True
    elif isinstance(owl_axiom, OWLSubObjectPropertyOfAxiom):
        # A subproperty of itself is a tautology
        if owl_axiom.get_sub_property() == owl_axiom.get_super_property():
            return True
        # Every object property is a subproperty of owl:topObjectProperty
        if owl_axiom.get_super_property() == OWLTopObjectProperty:
            return True
        # owl:bottomObjectProperty is a subproperty of every object property
        if owl_axiom.get_sub_property() == OWLBottomObjectProperty:
            return True
    elif isinstance(owl_axiom, OWLSubDataPropertyOfAxiom):
        # A subproperty of itself is a tautology
        if owl_axiom.get_sub_property() == owl_axiom.get_super_property():
            return True
        # Every data property is a subproperty of owl:topDataProperty
        if owl_axiom.get_super_property() == OWLTopDataProperty:
            return True
        # owl:bottomDataProperty is a subproperty of every data property
        if owl_axiom.get_sub_property() == OWLBottomDataProperty:
            return True
    elif isinstance(owl_axiom, OWLClassAssertionAxiom):
        # Every individual is an instance of owl:Thing
        if owl_axiom.get_class_expression() == OWLThing:
            return True
    elif isinstance(owl_axiom, OWLObjectPropertyAssertionAxiom):
        # Every pair of individuals is related by owl:topObjectProperty
        if owl_axiom.get_property() == OWLTopObjectProperty:
            return True
    elif isinstance(owl_axiom, OWLPropertyDomainAxiom):
        # The domain of owl:topObjectProperty is owl:Thing
        if owl_axiom.get_property() == OWLTopObjectProperty and owl_axiom.get_domain() == OWLThing:
            return True
    elif isinstance(owl_axiom, OWLObjectPropertyRangeAxiom):
        # The range of owl:topObjectProperty is owl:Thing
        if owl_axiom.get_property() == OWLTopObjectProperty and owl_axiom.get_range() == OWLThing:
            return True
    elif isinstance(owl_axiom, OWLDisjointClassesAxiom):
        # Disjointness between a class and owl:Nothing is a tautology
        if OWLNothing in set(owl_axiom.class_expressions()):
            return True
    elif isinstance(owl_axiom, OWLEquivalentClassesAxiom):
        # Every class is equivalent to itself
        if len(set(owl_axiom.class_expressions())) == 1:
            return True
    elif isinstance(owl_axiom, OWLDisjointObjectPropertiesAxiom):
        # Disjointness between a property and owl:bottomObjectProperty is a tautology
        if OWLBottomObjectProperty in set(owl_axiom.properties()):
            return True
    elif isinstance(owl_axiom, OWLEquivalentObjectPropertiesAxiom):
        # Every property is equivalent to itself
        if len(set(owl_axiom.properties())) == 1:
            return True
    elif isinstance(owl_axiom, OWLDisjointDataPropertiesAxiom):
        # Disjointness between a property and owl:bottomDataProperty is a tautology
        if OWLBottomDataProperty in set(owl_axiom.properties()):
            return True
    elif isinstance(owl_axiom, OWLEquivalentDataPropertiesAxiom):
        # Every property is equivalent to itself
        if len(set(owl_axiom.properties())) == 1:
            return True
    return False


def is_tautology(owl_axiom: OWLAxiom) -> bool:
    """Check if the given OWL axiom is a tautology.

    Uses a rigorous check (empty ontology => axiom).
    """
    # Fast check for simple tautologies
    if is_tautology_simple(owl_axiom):
        return True
    # Create an empty ontology (expensive)
    empty_ontology = SyncOntology("empty_ontology.owl", load=False)
    from owlapy.owl_reasoner import SyncReasoner

    reasoner = SyncReasoner(empty_ontology)
    # Check if the axiom is entailed by the empty ontology
    is_entailed = reasoner.is_entailed(owl_axiom)
    return is_entailed


def is_atomic_ce(ce: OWLClassExpression) -> bool:
    """Check if the given OWL class expression is an atomic concept.

    An atomic concept is either a named class, its negation, or a single individual.

    Args:
        ce (OWLClassExpression): The OWL class expression to check.

    Returns:
        bool: True if the class expression is an atomic concept, False otherwise.
    """
    # TODO: I'll do this later
    if isinstance(ce, OWLClass):
        return True
    elif isinstance(ce, OWLObjectOneOf):
        individuals = list(ce.individuals())
        if len(individuals) == 1 and isinstance(individuals[0], OWLNamedIndividual):
            return True
    elif isinstance(ce, OWLObjectComplementOf):
        operand = ce.get_operand()
        if isinstance(operand, OWLClass):
            return True
    return False


def is_atomic_ope(ope: OWLObjectPropertyExpression) -> bool:
    """Check if the given OWL object property expression is an atomic object property.

    An atomic object property is a named object property.

    Args:
        ope (OWLObjectPropertyExpression): The OWL object property expression to check.

    Returns:
        bool: True if the object property expression is an atomic object property, False otherwise.
    """
    if isinstance(ope, OWLObjectProperty):
        return True
    return False


def is_atomic_dpe(dpe: OWLDataPropertyExpression) -> bool:
    """Check if the given OWL data property expression is an atomic data property.

    An atomic data property is a named data property.

    Args:
        dpe (OWLDataPropertyExpression): The OWL data property expression to check.

    Returns:
        bool: True if the data property expression is an atomic data property, False otherwise.
    """
    if isinstance(dpe, OWLDataProperty):
        return True
    return False


def is_atomic_property_subsumption(owl_axiom: OWLAxiom) -> bool:
    if isinstance(owl_axiom, OWLSubObjectPropertyOfAxiom):
        sub_property = owl_axiom.get_sub_property()
        super_property = owl_axiom.get_super_property()
        if is_atomic_ope(sub_property) and is_atomic_ope(super_property):
            return True
    elif isinstance(owl_axiom, OWLSubDataPropertyOfAxiom):
        sub_property = owl_axiom.get_sub_property()
        super_property = owl_axiom.get_super_property()
        if is_atomic_dpe(sub_property) and is_atomic_dpe(super_property):
            return True


def is_atomic_subsumption(owl_axiom: OWLAxiom) -> bool:
    """Check if the given OWL axiom is an atomic subsumption axiom.

    An atomic subsumption axiom is a subclass axiom where both the subclass and superclass are atomic concepts.
    An atomic concept is either a named class, its negation, or a single individual.

    Args:
        owl_axiom (OWLAxiom): The OWL axiom to check.

    Returns:
        bool: True if the axiom is an atomic subsumption axiom, False otherwise.
    """
    if isinstance(owl_axiom, OWLSubClassOfAxiom):
        sub_class = owl_axiom.get_sub_class()
        super_class = owl_axiom.get_super_class()
        if is_atomic_ce(sub_class) and is_atomic_ce(super_class):
            return True
    elif isinstance(owl_axiom, OWLDisjointClassesAxiom):
        class_expressions = list(owl_axiom.class_expressions())
        if len(class_expressions) == 2:
            ce1, ce2 = class_expressions
            if is_atomic_ce(ce1) and is_atomic_ce(ce2):
                return True
    elif isinstance(owl_axiom, OWLEquivalentClassesAxiom):
        class_expressions = list(owl_axiom.class_expressions())
        if len(class_expressions) == 2:
            ce1, ce2 = class_expressions
            if is_atomic_ce(ce1) and is_atomic_ce(ce2):
                return True
    return False


def is_atomic_subclass_of(owl_axiom: OWLSubClassOfAxiom) -> bool:
    """Check if the given OWL SubClassOf axiom is an atomic subclass axiom.

    An atomic subclass axiom is a subclass axiom where both the subclass and superclass are atomic concepts.

    Args:
        owl_axiom (OWLSubClassOfAxiom): The OWL axiom to check.

    Returns:
        bool: True if the axiom is an atomic subclass axiom, False otherwise.
    """
    if not isinstance(owl_axiom, OWLSubClassOfAxiom):
        raise ValueError("The given axiom is not a SubClassOf axiom.")
    sub_class = owl_axiom.get_sub_class()
    super_class = owl_axiom.get_super_class()
    if is_atomic_ce(sub_class) and is_atomic_ce(super_class):
        return True
    return False


def is_atomic_class_assertion(owl_axiom: OWLClassAssertionAxiom) -> bool:
    """Check if the given OWL ClassAssertion axiom is an atomic class assertion axiom.

    An atomic class assertion axiom is a class assertion axiom where the class expression is an atomic concept.

    Args:
        owl_axiom (OWLClassAssertionAxiom): The OWL axiom to check.

    Returns:
        bool: True if the axiom is an atomic class assertion axiom, False otherwise.
    """
    if not isinstance(owl_axiom, OWLClassAssertionAxiom):
        raise ValueError("The given axiom is not a ClassAssertion axiom.")
    class_expression = owl_axiom.get_class_expression()
    if is_atomic_ce(class_expression) and isinstance(
        owl_axiom.get_individual(), OWLNamedIndividual
    ):
        return True
    return False


def is_atomic_equivalent_classes(owl_axiom: OWLEquivalentClassesAxiom) -> bool:
    """Check if the given OWL EquivalentClasses axiom is an atomic equivalent classes axiom.

    An atomic equivalent classes axiom is an equivalent classes axiom with two operands where both class expressions are atomic concepts.

    Args:
        owl_axiom (OWLEquivalentClassesAxiom): The OWL axiom to check.

    Returns:
        bool: True if the axiom is an atomic equivalent classes axiom, False otherwise.
    """
    if not isinstance(owl_axiom, OWLEquivalentClassesAxiom):
        raise ValueError("The given axiom is not an EquivalentClasses axiom.")
    class_expressions = owl_axiom.class_expressions
    if len(class_expressions) != 2:
        return False
    ce1, ce2 = class_expressions
    if is_atomic_ce(ce1) and is_atomic_ce(ce2):
        return True
    return False


def is_atomic_disjoint_classes(owl_axiom: OWLDisjointClassesAxiom) -> bool:
    """Check if the given OWL DisjointClasses axiom is an atomic disjoint classes axiom.

    An atomic disjoint classes axiom is a disjoint classes axiom with two operands where both class expressions are atomic concepts.

    Args:
        owl_axiom (OWLDisjointClassesAxiom): The OWL axiom to check.

    Returns:
        bool: True if the axiom is an atomic disjoint classes axiom, False otherwise
    """
    if not isinstance(owl_axiom, OWLDisjointClassesAxiom):
        raise ValueError("The given axiom is not a DisjointClasses axiom.")
    class_expressions = owl_axiom.class_expressions
    if len(class_expressions) != 2:
        return False
    ce1, ce2 = class_expressions
    if is_atomic_ce(ce1) and is_atomic_ce(ce2):
        return True
    return False
