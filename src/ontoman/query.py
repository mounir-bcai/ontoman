import logging

import pandas as pd
from func_timeout import FunctionTimedOut, func_set_timeout
from owlapy.class_expression import (
    OWLClass,
    OWLClassExpression,
    OWLObjectComplementOf,
)
from owlapy.iri import IRI
from owlapy.namespaces import Namespaces
from owlapy.owl_axiom import OWLAxiom, OWLSubClassOfAxiom
from owlapy.owl_individual import OWLNamedIndividual
from owlapy.owl_reasoner import SyncReasoner
from owlapy_bgp.engine import BGPDataSet, QueryExecutor

from .functional_parse import FunctionalSyntaxParser
from .functional_render import (
    FunctionalOWLSyntaxOWLObjectRenderer,
    SimpleShortFormFunctionalProvider,
)
from .manager import OntologyManager
from .reasoning import get_types

logger = logging.getLogger(__name__)


class OntologyQueryTools:
    def __init__(
        self,
        ontology_manager: OntologyManager,
        reasoner_name: str = "HermiT",
        enable_bgp: bool = False,
        timeout: int = 120,
    ):
        self.ontology_manager = ontology_manager
        self.ontology = ontology_manager.ontology
        self.reasoner_name = reasoner_name
        self.reasoner = SyncReasoner(self.ontology, reasoner=reasoner_name)
        prefixes_dict = self.ontology.get_prefixes()
        self.namespaces = []
        for prefix, uri in prefixes_dict.items():
            if prefix == "xml":
                continue
            self.namespaces.append(Namespaces(prefix, uri))

        self.parser = FunctionalSyntaxParser(
            default_ns=prefixes_dict.get(""), namespaces=prefixes_dict
        )
        self.sfp = SimpleShortFormFunctionalProvider(other_namespaces=self.namespaces)
        self.renderer = FunctionalOWLSyntaxOWLObjectRenderer(short_form_provider=self.sfp)
        # Try load bgp with timeout
        self.enabled_bgp = enable_bgp
        # self.dataset = (
        #     BGPDataSet(self.ontology_manager.ontology) if enable_bgp else None
        # )
        if enable_bgp:
            try:
                func_set_timeout(timeout)(self.load_bgp_dataset)()
            except FunctionTimedOut:
                logger.error(
                    f"Timeout of {timeout} seconds reached while loading BGP dataset for ontology: {self.ontology_manager.ontology}"
                )
                self.enabled_bgp = False
                self.dataset = None
            except Exception as e:
                logger.error(
                    f"Error while loading BGP dataset for ontology: {self.ontology_manager.ontology}. Error: {e}"
                )
                self.enabled_bgp = False
                self.dataset = None
        else:
            self.dataset = None
        self.timeout = timeout

    def load_bgp_dataset(self):
        """
        Load the BGP dataset for the ontology.
        This is only needed if you want to execute SPARQL queries on the ontology.
        """
        if not self.enabled_bgp:
            raise RuntimeError(
                "SPARQL BGP queries are not enabled. Please enable them when creating the OntologyQueryTools instance. "
                "Note that this requires the dedicated JVM to be started at the beginning of the main script:\n"
                "```python\n"
                "# Must be started to run BGP queries\n"
                "from owlapy_bgp.utils import startJVMWithBGP\n"
                "startJVMWithBGP()\n"
                "```"
            )
        self.dataset = BGPDataSet(self.ontology_manager.ontology)

    def get_prefixes(self) -> dict:
        """
        Get the prefixes from the ontology.
        """
        return self.ontology.get_prefixes()

    def set_prefix(self, prefix: str, uri: str):
        """
        Set a prefix in the ontology.
        """
        self.ontology.set_prefix(prefix, uri)
        self.sfp.set_prefix(prefix, uri)

    def remove_prefix(self, prefix: str):
        """
        Remove a prefix from the ontology.
        """
        self.ontology.remove_prefix(prefix)
        self.sfp.remove_prefix(prefix)

    def reset_reasoner(self):
        """
        Reset the reasoner to ensure it is up-to-date with the ontology.
        """
        logger.info("Resetting reasoner")
        self.reasoner = SyncReasoner(self.ontology, reasoner=self.reasoner_name)

    def has_consistent_ontology(self) -> bool:
        """
        Check if the ontology is consistent.
        """
        logger.info("Checking if ontology is consistent")
        return self.reasoner.has_consistent_ontology()

    def _get_subclasses(self, class_expression: OWLClassExpression) -> list[OWLClass]:
        """
        Get the subclasses of a class expression under the open-world assumption.
        """
        self.ontology_manager._check_if_in_signature(list(class_expression.signature()))
        subclasses = list(
            self.reasoner.sub_classes(class_expression, direct=False, include_bottom_entity=False)
        )
        if not isinstance(class_expression, OWLClass):
            # also getting equivalent classes
            equivalent_classes = list(self.reasoner.equivalent_classes(class_expression))
            subclasses.extend(equivalent_classes)
        logger.info(f"Found {len(subclasses)} subclasses of class expression: {class_expression}")
        return subclasses

    def parse_ce(self, ce_str: str) -> OWLClassExpression:
        """
        Parse a class expression in OWL functional syntax.
        """
        logger.info(f"Parsing class expression: {ce_str}")
        axiom = f"SubClassOf({ce_str} owl:Thing)"
        try:
            axiom: OWLSubClassOfAxiom = self.parser.parse_axiom(axiom)
        except Exception as e:
            print(f"Error parsing axiom: {axiom}")
            raise e

        ce = axiom.get_sub_class()
        return ce

    def get_subclasses(self, class_expression: str) -> list[str]:
        """
        Get the subclasses of a class expression under the open-world assumption.
        Prefixes from the ontology are accepted.
        """
        ce = self.parse_ce(class_expression)
        func = (
            func_set_timeout(self.timeout)(self._get_subclasses)
            if self.timeout
            else self._get_subclasses
        )
        try:
            subclasses = func(ce)
        except FunctionTimedOut:
            # Special handling of FunctionTimedout
            # which for some reason is a subclass of BaseException and not Exception
            # therefore is not caught by the generic Exception handler
            logger.error(
                f"Timeout of {self.timeout} seconds reached while getting subclasses of class expression: {class_expression}"
            )
            raise TimeoutError(
                f"Timeout of {self.timeout} seconds reached while getting subclasses of class expression: {class_expression}"
            )
        subclasses_str = []
        for subclass in subclasses:
            try:
                subclasses_str.append(self.renderer.render(subclass))
            except Exception as e:
                print(f"Error rendering subclass: {subclass}")
                raise e
        return subclasses_str

    def _get_individuals(self, class_expression: OWLClassExpression) -> list[OWLNamedIndividual]:
        """
        Get the named individuals of a class expression under the open-world assumption.
        """
        self.ontology_manager._check_if_in_signature(list(class_expression.signature()))
        individuals = list(self.reasoner.instances(class_expression, direct=False))
        logger.info(f"Found {len(individuals)} individuals of class expression: {class_expression}")
        return individuals

    def get_individuals(self, class_expression: str) -> list[str]:
        """
        Get the named individuals of a class expression under the open-world assumption.
        Prefixes from the ontology are accepted.
        """
        logger.info(f"Getting individuals of class expression: {class_expression}")
        func = (
            func_set_timeout(self.timeout)(self._get_individuals)
            if self.timeout
            else self._get_individuals
        )
        ce = self.parse_ce(class_expression)
        try:
            individuals = func(ce)
        except FunctionTimedOut:
            logger.error(
                f"Timeout of {self.timeout} seconds reached while getting individuals of class expression: {class_expression}"
            )
            raise TimeoutError(
                f"Timeout of {self.timeout} seconds reached while getting individuals of class expression: {class_expression}"
            )
        individuals_str = []
        for individual in individuals:
            try:
                individuals_str.append(self.renderer.render(individual))
            except Exception as e:
                print(f"Error rendering individual: {individual}")
                raise e
        return individuals_str

    def get_not_subclasses(self, class_expression: str) -> list[str]:
        """
        Get the subclasses of the complement of a class expression under the open-world assumption.
        Prefixes from the ontology are accepted.
        """
        logger.info(f"Getting subclasses of the complement of class expression: {class_expression}")
        ce = self.parse_ce(class_expression)
        self.ontology_manager._check_if_in_signature(list(ce.signature()))
        not_ce = OWLObjectComplementOf(ce)
        subclasses = list(
            self.reasoner.sub_classes(not_ce, direct=False, include_bottom_entity=False)
        )
        logger.info(
            f"Found {len(subclasses)} subclasses of the complement of class expression: {class_expression}"
        )
        subclasses_str = []
        for subclass in subclasses:
            try:
                subclasses_str.append(self.renderer.render(subclass))
            except Exception as e:
                print(f"Error rendering subclass: {subclass}")
                raise e
        return subclasses_str

    def get_not_individuals(self, class_expression: str) -> list[str]:
        """
        Get the named individuals of the complement of a class expression under the open-world assumption.
        Prefixes from the ontology are accepted.
        """
        logger.info(
            f"Getting individuals of the complement of class expression: {class_expression}"
        )
        ce = self.parse_ce(class_expression)
        self.ontology_manager._check_if_in_signature(list(ce.signature()))
        not_ce = OWLObjectComplementOf(ce)
        individuals = list(self.reasoner.instances(not_ce, direct=False, timeout=self.timeout))
        logger.info(
            f"Found {len(individuals)} individuals of the complement of class expression: {class_expression}"
        )
        individuals_str = []
        for individual in individuals:
            try:
                individuals_str.append(self.renderer.render(individual))
            except Exception as e:
                print(f"Error rendering individual: {individual}")
                raise e
        return individuals_str

    def _check_entailed(self, axiom: OWLAxiom) -> bool:
        """
        Check if an axiom is entailed by the ontology.
        Note that this runs under the open-world assumption, so if the axiom is not entailed, it does not mean that it is false.
        """
        self.ontology_manager._check_if_in_signature(list(axiom.signature()))
        result = self.reasoner.is_entailed(axiom, timeout=self.timeout)
        logger.info(f"Axiom is entailed: {result}")
        return result

    def check_entailed(self, axiom: str) -> bool:
        """
        Check if an axiom in OWL Functional Syntax is entailed by the ontology.
        Note that this runs under the open-world assumption, so if the axiom is not entailed, it does not mean that it is false.
        Prefixes from the ontology are accepted.
        """
        logger.info(f"Checking if axiom is entailed: {axiom}")
        try:
            axiom: OWLAxiom = self.parser.parse_axiom(axiom)
        except Exception as e:
            print(f"Error parsing axiom: {axiom}")
            raise e
        return self._check_entailed(axiom)

    def _get_types(self, individual: OWLNamedIndividual) -> list[OWLClass]:
        """
        Get the types of an individual using the reasoner.
        """
        self.ontology_manager._check_if_in_signature(list(individual.signature()))
        types = get_types(self.ontology, individual, self.reasoner, direct=False)
        logger.info(
            f"Found {len(types)} types of individual: {individual} using reasoner: {self.reasoner_name}"
        )
        return list(types)

    def get_types(self, individual: str) -> list[str]:
        """
        Get the types of an individual in OWL Functional Syntax using the reasoner.
        Prefixes from the ontology are accepted.
        """
        logger.info(f"Getting types of individual: {individual}")
        try:
            individual: OWLNamedIndividual = self.parser.parse_individual(individual)
        except Exception as e:
            print(f"Error parsing individual: {individual}")
            raise e
        func = func_set_timeout(self.timeout)(self._get_types) if self.timeout else self._get_types
        try:
            types = func(individual)
        except FunctionTimedOut:
            logger.error(
                f"Timeout of {self.timeout} seconds reached while getting types of individual: {individual}"
            )
            raise TimeoutError(
                f"Timeout of {self.timeout} seconds reached while getting types of individual: {individual}"
            )
        types_str = []
        for t in types:
            try:
                types_str.append(self.renderer.render(t))
            except Exception as e:
                print(f"Error rendering type: {t}")
                raise e
        return types_str

    def _get_explanation(self, axiom: OWLAxiom) -> list[OWLAxiom]:
        """
        Get an explanation for an axiom.
        Note that this runs under the open-world assumption, so if the axiom is not entailed, it does not mean that it is false.
        """
        self.ontology_manager._check_if_in_signature(list(axiom.signature()))
        explanations = self.reasoner.create_axiom_justifications(axiom, 5)
        shortest_explanation = min(explanations, key=lambda x: len(x))
        logger.info(
            f"Found {len(shortest_explanation)} axioms in the shortest explanation for axiom: {axiom}"
        )
        return shortest_explanation

    def get_explanation(self, axiom: str) -> list[str]:
        """
        Get a justification for an entailed axiom in OWL Functional Syntax.
        Note that this runs under the open-world assumption, so if the axiom is not entailed, it does not mean that it is false.
        Prefixes from the ontology are accepted.
        """
        logger.info(f"Getting explanation for axiom: {axiom}")
        try:
            axiom = self.parser.parse_axiom(axiom)
        except Exception as e:
            print(f"Error parsing axiom: {axiom}")
            raise e

        shortest_explanation = self._get_explanation(axiom)

        explanation_str = []
        for ax in shortest_explanation:
            try:
                explanation_str.append(self.renderer.render(ax))
            except Exception as e:
                print(f"Error rendering axiom: {ax}")
                raise e
        return explanation_str

    def get_object_properties(self) -> list[str]:
        """
        Get the object properties in the ontology.
        """
        logger.info("Getting object properties in the ontology")
        object_properties = self.ontology_manager.object_properties(True)

        object_properties_str = []
        for obj_prop in object_properties:
            try:
                object_properties_str.append(self.renderer.render(obj_prop))
            except Exception as e:
                print(f"Error rendering object property: {obj_prop}")
                raise e
        return object_properties_str

    def get_data_properties(self) -> list[str]:
        """
        Get the data properties in the ontology.
        """
        logger.info("Getting data properties in the ontology")
        data_properties = self.ontology_manager.data_properties(True)

        data_properties_str = []
        for data_prop in data_properties:
            try:
                data_properties_str.append(self.renderer.render(data_prop))
            except Exception as e:
                print(f"Error rendering data property: {data_prop}")
                raise e
        return data_properties_str

    def get_classes(self) -> list[str]:
        """
        Get the classes in the ontology.
        """
        logger.info("Getting classes in the ontology")
        classes = self.ontology_manager.classes(True)

        classes_str = []
        for cls in classes:
            try:
                classes_str.append(self.renderer.render(cls))
            except Exception as e:
                print(f"Error rendering class: {cls}")
                raise e
        return classes_str

    def get_named_individuals_in_ontology(self) -> list[str]:
        """
        Get the named individuals in the ontology.
        """
        logger.info("Getting named individuals in the ontology")
        individuals = self.ontology_manager.named_individuals(True)

        individuals_str = []
        for ind in individuals:
            try:
                individuals_str.append(self.renderer.render(ind))
            except Exception as e:
                print(f"Error rendering individual: {ind}")
                raise e
        return individuals_str

    def get_info(self, entity_str: str) -> dict:
        """
        Get information about an entity with an IRI in the ontology.
        It has to be an IRI, full or prefixed.
        If full, it has to be between angle brackets, e.g. <http://example.org/MyClass>.
        """
        # Check IRI
        if entity_str.startswith("<") and entity_str.endswith(">"):
            iri = IRI.create(entity_str[1:-1])
        else:
            # Check prefixed IRI
            if ":" not in entity_str:
                raise ValueError(
                    f"Invalid entity string: {entity_str}. It has to be an IRI, full or prefixed."
                )
            prefix, local_name = entity_str.split(":", 1)
            prefix_iri = self.ontology_manager.ontology.get_prefixes().get(prefix)
            if prefix_iri is None:
                raise ValueError(f"Invalid entity string: {entity_str}. Unknown prefix: {prefix}.")
            iri = IRI.create(prefix_iri + local_name)
        output = self.ontology_manager.get_entity_info(iri)
        output["entity"] = entity_str
        return output

    def _execute_sparql_bgp(self, sparql_query: str) -> pd.DataFrame:
        if not self.enabled_bgp:
            raise RuntimeError(
                "SPARQL BGP queries are not enabled. Please enable them when creating the OntologyQueryTools instance. "
                "Note that this requires the dedicated JVM to be started at the beginning of the main script:\n"
                "```python\n"
                "# Must be started to run BGP queries\n"
                "from owlapy_bgp.utils import startJVMWithBGP\n"
                "startJVMWithBGP()\n"
                "```"
            )
        logger.info(f"Executing SPARQL BGP query: {sparql_query}")
        executor = QueryExecutor()
        try:
            results = executor.execute_query(sparql_query, self.dataset)
        except Exception as e:
            print(f"Error executing SPARQL BGP query: {sparql_query}")
            raise e
        return results

    def execute_sparql_bgp(self, sparql_query: str) -> list[dict]:
        """
        Execute a SPARQL query on the ontology.
        The query is reasoning-aware and accounts for ontological BGPs.
        All prefixes must be indicated in the query header.

        Example: What are the known meat toppings of American pizza?
        Here, `hasTopping` is an object property, and `MeatTopping` is a class, so plain ABox queries do not work.
        There is also no class expression that can be used to query this, since query asks for the filler of a restriction on a property, which is only expressible in second-order logic.
        Roughly, in second-order logic:
        ?T : (\forall y, T(y) \\implies MeatTopping(y)) \\wedge (\forall x, American(x) \\implies \\exists z, hasTopping(x, z) \\wedge T(z))
        This is equivalent to the SPARQL query:
        ```
        PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
        PREFIX pizza: <http://www.co-ode.org/ontologies/pizza/pizza.owl#>
        PREFIX owl: <http://www.w3.org/2002/07/owl#>

        SELECT ?topping WHERE {
        pizza:American rdfs:subClassOf [ a owl:Restriction ;
                                        owl:onProperty pizza:hasTopping ;
                                        owl:someValuesFrom ?topping ] .
        ?topping rdfs:subClassOf pizza:MeatTopping .
        }
        ```
        which would be unqueriable via class expressions alone.

        Args:
            sparql_query (str): The SPARQL query to execute.

        Returns:
            list[dict]: A list of dictionaries representing the query results, where each dictionary corresponds to
        """
        func = (
            func_set_timeout(self.timeout)(self._execute_sparql_bgp)
            if self.timeout
            else self._execute_sparql_bgp
        )
        try:
            results = func(sparql_query)
        except FunctionTimedOut:
            logger.error(
                f"Timeout of {self.timeout} seconds reached while executing SPARQL BGP query: {sparql_query}"
            )
            raise TimeoutError(
                f"Timeout of {self.timeout} seconds reached while executing SPARQL BGP query"
            )
        # Convert results to list of dicts
        results_list = []
        for index, row in results.iterrows():
            result_dict = {}
            for col in results.columns:
                result_dict[col] = row[col]
            results_list.append(result_dict)
        return results_list

    def close(self):
        """
        Close the reasoner and free resources.
        """
        logger.info("Closing reasoner")
        self.reasoner.close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass
