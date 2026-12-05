from pathlib import Path

import rdflib
from owlapy.iri import IRI
from owlapy.owl_axiom import OWLAxiom
from owlapy.owl_ontology import SyncOntology


def convert_ontology(ontology_file: str | Path, output_serialization: str) -> Path:
    """Convert an ontology to a different serialization format.

    Args:
        ontology_file (str | Path): Path to the ontology file.
        output_serialization (str): Output serialization format.

    Raises:
        Exception: If there is an error parsing the ontology.

    Returns:
        Path: Path to the converted ontology file.
    """
    if isinstance(ontology_file, str):
        ontology_file = Path(ontology_file)

    with ontology_file.open("r") as f:
        ontology = f.read()

    # parse the ontology and return the graph
    try:
        ontology = rdflib.Graph().parse(data=ontology, format="ttl")
    except Exception as e:
        raise Exception(f"Error parsing the ontology: {e}") from e

    # get the output path, which is the input path with the new extension
    output_path = ontology_file.with_suffix(f".{output_serialization.lower()}")
    # convert the ontology to the desired serialization
    ontology.serialize(format=output_serialization, destination=output_path)
    return Path(output_path)


def contains_axiom(
    ontology: SyncOntology,
    axiom: OWLAxiom,
    ignore_annotations: bool = False,
    include_imports_closure: bool = False,
) -> bool:
    """Check if an ontology contains a certain axiom.
    This is a monkey patch that supports ontology imports.
    TODO: This should be implemented in OWLAPY instead.

    Args:
        ontology (SyncOntology): The ontology to check.
        axiom (OWLAxiom): The axiom to check for.
        ignore_annotations (bool, optional): Whether to ignore annotations when checking for the axiom. Defaults to False.
        include_imports_closure (bool, optional): Whether to include the import closure when checking for the axiom. Defaults to False.

    Returns:
        bool: True if the axiom is in the ontology, False otherwise.
    """
    # Do it through JVM since OWLAPY doesn't support this yet
    j_ontology = ontology.owlapi_ontology
    j_mapper = ontology.mapper
    j_axiom = j_mapper.map_(axiom)
    if ignore_annotations:
        return j_ontology.containsAxiomIgnoreAnnotations(j_axiom, include_imports_closure)
    return j_ontology.containsAxiom(j_axiom, include_imports_closure)


def merge_ontologies(
    ontologies: list[SyncOntology],
    update: bool = False,
    iri: str | IRI | None = None,
) -> SyncOntology:
    """Merge multiple ontologies into a single ontology.

    Args:
        ontologies (List[SyncOntology]): List of ontologies to merge.
        update (bool, optional): If True, the merged ontology will be obtained by updating the first ontology in the list. Otherwise, a new ontology will be created. Defaults to False.
        iri (Optional[Union[str, IRI]], optional): The IRI for the new merged ontology. If None, the IRI of the first ontology will be used. Defaults to None.

    Returns:
        SyncOntology: The merged ontology.
    """

    from org.semanticweb.owlapi.model import IRI as owlapi_IRI

    if not ontologies:
        raise ValueError("No ontologies provided for merging.")

    if iri is None:
        new_iri_str = ontologies[0].path
    else:
        new_iri_str = iri

    if isinstance(new_iri_str, str):
        j_new_iri = owlapi_IRI.create(new_iri_str)
    elif isinstance(new_iri_str, IRI):
        j_new_iri = owlapi_IRI.create(new_iri_str.str)
    else:
        raise TypeError(
            f"Unsupported type for ontology IRI: {type(new_iri_str)}. Expected str or IRI."
        )

    if not update:
        # Case 1: update = False

        # Import ontology copy parameters

        # Import ontology merger

        # Import ontology manager
        from org.semanticweb.owlapi.apibinding import OWLManager

        # Create a new ontology manager
        j_new_ontology_manager = OWLManager.createOWLOntologyManager()
        # Merge all ontologies into the new ontology
        prefixes = dict()
        for ontology in ontologies:
            prefixes.update(ontology.get_prefixes())
        j_ontologies = [ontology.owlapi_ontology for ontology in ontologies]

        # # Create a new Java OWLOntology with the merger
        # merger = OWLOntologyMerger(j_new_ontology_manager)
        # # Merge
        # j_final_ontology = merger.createMergedOntology(
        #     j_new_ontology_manager,
        #     j_new_iri,
        # )
        j_final_ontology = j_new_ontology_manager.createOntology(j_new_iri, j_ontologies)
        j_final_manager = j_final_ontology.getOWLOntologyManager()

        # Create a new SyncOntology with the merged ontology
        merged_ontology = SyncOntology(
            path=new_iri_str,
            load=False,
        )
        for prefix, iri in prefixes.items():
            merged_ontology.set_prefix(prefix, iri)
        merged_ontology.owlapi_manager = j_final_manager
        merged_ontology.owlapi_ontology = j_final_ontology
        return merged_ontology

    else:
        # Case 2: update = True
        # Update the first ontology in the list with the others
        base_ontology = ontologies[0]
        j_base_ontology = base_ontology.owlapi_ontology
        j_base_manager = base_ontology.owlapi_manager

        for ontology in ontologies[1:]:
            j_ontology = ontology.owlapi_ontology
            # Add all axioms from the other ontology to the base ontology
            j_base_manager.addAxioms(j_base_ontology, j_ontology.getAxioms())

        return base_ontology
