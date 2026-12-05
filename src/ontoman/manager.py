import datetime
import json
import logging
import os
import shutil
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any, Union

import networkx as nx
import rdflib

# Other axiom constructs
from owlapy import namespaces

# Main class constructs
from owlapy.class_expression import (
    OWLClass,
    OWLClassExpression,
    OWLNothing,
    OWLThing,
)
from owlapy.iri import IRI
from owlapy.namespaces import RDFS

# Main axiom constructs
# Domain-range axioms
from owlapy.owl_axiom import (
    OWLAnnotation,
    OWLAnnotationAssertionAxiom,
    OWLAnnotationProperty,
    OWLAxiom,
    OWLDataPropertyDomainAxiom,
    OWLDeclarationAxiom,
    OWLDisjointClassesAxiom,
    OWLObjectPropertyAssertionAxiom,
    OWLObjectPropertyDomainAxiom,
    OWLObjectPropertyRangeAxiom,
    OWLSubClassOfAxiom,
    OWLSubObjectPropertyOfAxiom,
)

# Individual constructs
from owlapy.owl_individual import (
    OWLIndividual,
    OWLNamedIndividual,
)

# Literal constructs
from owlapy.owl_literal import (
    # xsd:boolean
    OWLBottomDataProperty,
    OWLBottomObjectProperty,
    OWLLiteral,
    OWLTopDataProperty,
    # These are specific Python objects, and not instantiable classes
    # owl:topObjectProperty, owl:bottomObjectProperty, owl:topDataProperty, owl:bottomDataProperty
    OWLTopObjectProperty,
    # These are specific Python objects, and not instantiable classes
    # xsd:string
    StringOWLDatatype,
)
from owlapy.owl_object import OWLEntity
from owlapy.owl_ontology import SyncOntology

# Property constructs
from owlapy.owl_property import (
    OWLDataProperty,
    OWLObjectProperty,
    OWLObjectPropertyExpression,
)
from owlapy.owl_reasoner import SyncReasoner
from rdflib.extras.infixowl import Ontology as RdflibOntology

from .axiom import is_atomic_subsumption
from .functional_render import (
    FunctionalOWLSyntaxOWLObjectRenderer,
    SimpleShortFormFunctionalProvider,
)
from .utils import contains_axiom

# Reserved vocabulary
rdfs_label = OWLAnnotationProperty(IRI(namespace=RDFS.ns, remainder="label"))
rdfs_comment = OWLAnnotationProperty(IRI(namespace=RDFS.ns, remainder="comment"))

PathType = Union[str, Path, os.PathLike]

logger = logging.getLogger(__name__)


### Some basic blocks


def _is_in_signature(
    entity: OWLEntity, ontology: SyncOntology, include_imports_closure: bool = True
) -> bool:
    """Check if an entity is in the signature of the ontology."""
    if isinstance(entity, OWLClass):
        return ontology.contains_class_in_signature(
            entity, include_imports_closure=include_imports_closure
        )
    elif isinstance(entity, OWLObjectProperty):
        return ontology.contains_object_property_in_signature(
            entity, include_imports_closure=include_imports_closure
        )
    elif isinstance(entity, OWLDataProperty):
        return ontology.contains_data_property_in_signature(
            entity, include_imports_closure=include_imports_closure
        )
    elif isinstance(entity, OWLNamedIndividual):
        return ontology.contains_individual_in_signature(
            entity, include_imports_closure=include_imports_closure
        )
    elif isinstance(entity, OWLAnnotationProperty):
        return ontology.contains_annotation_property_in_signature(
            entity, include_imports_closure=include_imports_closure
        )
    else:
        raise TypeError(
            f"Entity must be an instance of OWLEntity (OWLClass, OWLObjectProperty, OWLDataProperty, OWLNamedIndividual, OWLAnnotationProperty), but got {type(entity)}"
        )


# Functions to add label and comment
def add_label(ontology: SyncOntology, entity: OWLEntity, label: str):
    if not isinstance(entity, OWLEntity):
        raise TypeError(
            f"The entity must be an instance of OWLEntity (OWLNamedIndividual, OWLClass, OWLObjectProperty, OWLDataProperty), but found {type(entity)}."
        )
    ontology.add_axiom(
        OWLAnnotationAssertionAxiom(
            subject=entity.iri,
            annotation=OWLAnnotation(
                property=rdfs_label, value=OWLLiteral(label, StringOWLDatatype)
            ),
        )
    )


def add_comment(ontology: SyncOntology, entity: OWLEntity, comment: str):
    if not isinstance(entity, OWLEntity):
        raise TypeError(
            f"The entity must be an instance of OWLEntity (OWLNamedIndividual, OWLClass, OWLObjectProperty, OWLDataProperty), but found {type(entity)}."
        )
    ontology.add_axiom(
        OWLAnnotationAssertionAxiom(
            subject=entity.iri,
            annotation=OWLAnnotation(
                property=rdfs_comment, value=OWLLiteral(comment, StringOWLDatatype)
            ),
        )
    )


def declare_and_define_entity(
    ontology: SyncOntology,
    entity: OWLEntity,
    label: str | None = None,
    comment: str | None = None,
):
    # Type check
    if not isinstance(entity, OWLEntity):
        raise TypeError(
            f"The entity must be an instance of OWLEntity (OWLNamedIndividual, OWLClass, OWLObjectProperty, OWLDataProperty), but found {type(entity)}."
        )
    ontology.add_axiom(OWLDeclarationAxiom(entity=entity))
    if label:
        add_label(ontology, entity, label)
    if comment:
        add_comment(ontology, entity, comment)


def add_object_property_assertion(
    ontology: SyncOntology,
    subject: OWLIndividual,
    property_: OWLObjectProperty,
    object_: OWLIndividual,
):
    if not isinstance(subject, OWLIndividual):
        raise TypeError(
            f"The subject must be an instance of OWLIndividual (e.g., OWLNamedIndividual, OWLAnonymousIndividual), but found {type(subject)}."
        )
    if not isinstance(property_, OWLObjectPropertyExpression):
        raise TypeError(
            f"The property must be an instance of OWLObjectPropertyExpression, but found {type(property_)}."
        )
    if not isinstance(object_, OWLIndividual):
        raise TypeError(
            f"The object must be an instance of OWLIndividual (e.g., OWLNamedIndividual, OWLAnonymousIndividual), but found {type(object_)}."
        )
    # Note: here the subject and object_ CANNOT be OWLClasses
    ontology.add_axiom(
        OWLObjectPropertyAssertionAxiom(subject=subject, property_=property_, object_=object_)
    )


def import_ontology_owlapy(target_ontology: SyncOntology, source_ontology: SyncOntology):
    # Preserve the full import closure by copying the source ontology and all of
    # its imported ontologies, then recreating the import links in the target.
    from org.semanticweb.owlapi.model import AddImport
    from org.semanticweb.owlapi.model.parameters import OntologyCopy

    j_target_manager = target_ontology.owlapi_ontology.getOWLOntologyManager()
    j_data_factory = j_target_manager.getOWLDataFactory()
    j_source_root = source_ontology.owlapi_ontology

    already_present_iris = {
        str(j_ontology.getOntologyID().getOntologyIRI().get())
        for j_ontology in target_ontology.owlapi_ontology.getImportsClosure()
        if j_ontology.getOntologyID().getOntologyIRI().isPresent()
    }
    copied_ontologies = {}
    for j_source in j_source_root.getImportsClosure():
        if not j_source.getOntologyID().getOntologyIRI().isPresent():
            continue

        j_source_iri = j_source.getOntologyID().getOntologyIRI().get()
        j_source_iri_str = str(j_source_iri)
        if j_source_iri_str in already_present_iris:
            continue

        copied_ontologies[j_source_iri_str] = j_target_manager.copyOntology(
            j_source, OntologyCopy.SHALLOW
        )

    # Resolve imports in the copied ontologies

    for j_source in j_source_root.getImportsClosure():
        if not j_source.getOntologyID().getOntologyIRI().isPresent():
            continue

        j_source_iri_str = str(j_source.getOntologyID().getOntologyIRI().get())
        j_target = copied_ontologies.get(j_source_iri_str)
        if j_target is None:
            continue

        for j_import_declaration in j_source.getImportsDeclarations():
            if any(
                str(existing_import.getIRI()) == str(j_import_declaration.getIRI())
                for existing_import in j_target.getImportsDeclarations()
            ):
                continue

            j_target_manager.applyChange(
                AddImport(
                    j_target,
                    j_data_factory.getOWLImportsDeclaration(j_import_declaration.getIRI()),
                )
            )

    # Resolve imports in the target ontology that imports the source ontology

    if j_source_root.getOntologyID().getOntologyIRI().isPresent():
        j_root_iri_str = str(j_source_root.getOntologyID().getOntologyIRI().get())
        if j_root_iri_str not in already_present_iris:
            j_target_manager.applyChange(
                AddImport(
                    target_ontology.owlapi_ontology,
                    j_data_factory.getOWLImportsDeclaration(
                        j_source_root.getOntologyID().getOntologyIRI().get()
                    ),
                )
            )


def import_many_ontologies_owlapy(
    target_ontology: SyncOntology, source_ontologies: list[SyncOntology]
):
    # The difference with above is that the many source ontologies
    # may import each other, but we don't know how exactly
    # we want to preserve the import closure of all of them

    from org.semanticweb.owlapi.model import AddImport
    from org.semanticweb.owlapi.model.parameters import OntologyCopy

    j_target_manager = target_ontology.owlapi_ontology.getOWLOntologyManager()
    j_data_factory = j_target_manager.getOWLDataFactory()

    already_present_iris = {
        str(j_ontology.getOntologyID().getOntologyIRI().get())
        for j_ontology in target_ontology.owlapi_ontology.getImportsClosure()
        if j_ontology.getOntologyID().getOntologyIRI().isPresent()
    }
    copied_ontologies = {}
    j_source_roots = [s.owlapi_ontology for s in source_ontologies]
    for j_source_root in j_source_roots:
        for j_source in j_source_root.getImportsClosure():
            if not j_source.getOntologyID().getOntologyIRI().isPresent():
                continue

            j_source_iri = j_source.getOntologyID().getOntologyIRI().get()
            j_source_iri_str = str(j_source_iri)
            if j_source_iri_str in already_present_iris:
                continue

            copied_ontologies[j_source_iri_str] = j_target_manager.copyOntology(
                j_source, OntologyCopy.SHALLOW
            )

    # Now, recreate the import links in the target ontology
    for j_source_root in j_source_roots:
        for j_source in j_source_root.getImportsClosure():
            if not j_source.getOntologyID().getOntologyIRI().isPresent():
                continue

            j_source_iri_str = str(j_source.getOntologyID().getOntologyIRI().get())
            j_target = copied_ontologies.get(j_source_iri_str)
            if j_target is None:
                continue

            for j_import_declaration in j_source.getImportsDeclarations():
                if any(
                    str(existing_import.getIRI()) == str(j_import_declaration.getIRI())
                    for existing_import in j_target.getImportsDeclarations()
                ):
                    continue

                j_target_manager.applyChange(
                    AddImport(
                        j_target,
                        j_data_factory.getOWLImportsDeclaration(j_import_declaration.getIRI()),
                    )
                )

        if j_source_root.getOntologyID().getOntologyIRI().isPresent():
            j_root_iri_str = str(j_source_root.getOntologyID().getOntologyIRI().get())
            if j_root_iri_str not in already_present_iris:
                j_target_manager.applyChange(
                    AddImport(
                        target_ontology.owlapi_ontology,
                        j_data_factory.getOWLImportsDeclaration(
                            j_source_root.getOntologyID().getOntologyIRI().get()
                        ),
                    )
                )


class OntologyManager:
    def __init__(
        self,
        name: str,
        default_namespace: str = "http://example.org/ontology#",
        default_prefix: str | None = None,
        documentation_namespace: str = "http://example.org/documentation#",
        documentation_prefix: str = "docs",
        output_path: Path | None = None,
        initial_ontology_path: str | Path | None = None,
        allow_iri_punning: bool = True,
        reasoner_name: str = "HermiT",
    ):
        # TODO: Add stuff as needed
        self.ontology: SyncOntology | None = None
        self.default_namespace = default_namespace
        self.default_prefix = default_prefix
        # Prefix to namespace
        self.prefixes = {self.default_prefix: self.default_namespace}
        self.path: Path | None = None
        self.documentation_namespace = documentation_namespace
        self.documentation_prefix = documentation_prefix
        self.docs_annotation_property = OWLAnnotationProperty(
            IRI(namespace=self.documentation_namespace, remainder="documentation")
        )
        self.output_path = output_path
        self.initial_ontology_path = initial_ontology_path
        self.name = name
        self.allow_iri_punning = allow_iri_punning
        self.imports: dict[str, OntologyManager] = {}
        self.reasoner_name = reasoner_name

    @staticmethod
    def from_path(
        ontology_path: PathType | list[PathType],
        name: str = "my_ontology",
    ) -> "OntologyManager":
        """Load an ontology from a file or directory and return an OntologyManager instance."""
        ontology_path = (
            Path(ontology_path) if isinstance(ontology_path, (str, os.PathLike)) else ontology_path
        )
        if not ontology_path.exists():
            raise FileNotFoundError(f"Ontology path {ontology_path} does not exist.")
        if ontology_path.is_dir():
            # Load all ontology files in the directory
            ontology_files = (
                list(ontology_path.glob("*.owl"))
                + list(ontology_path.glob("*.ttl"))
                + list(ontology_path.glob("*.xml"))
            )
            if not ontology_files:
                raise FileNotFoundError(f"No ontology files found in directory {ontology_path}.")
        else:
            ontology_files = [ontology_path]

        ontology_manager = OntologyManager(name=name)
        ontology_manager.initialize_ontology(
            ontology_path=(ontology_files if len(ontology_files) > 1 else ontology_files[0]),
            load=True,
        )
        return ontology_manager

    def _check_ontology_initialized(self):
        if self.ontology is None:
            raise ValueError(
                "Ontology is not initialized. Please call initialize_ontology() first."
            )

    def initialize_ontology(self, ontology_path: PathType | list[PathType], load: bool = False):
        """Initialize the ontology manager with an ontology from the given path.

        Args:
            ontology_path (Union[PathType, List[PathType]]): The path to the ontology file(s).
            load (bool): Whether to load the ontology from the file. If False, an empty ontology is created.
        """
        prefixes = dict()
        # If the ontology path is a directory, fetch all .owl or .ttl files in it
        if isinstance(ontology_path, (str, Path)) and Path(ontology_path).is_dir():
            ontology_files = list(Path(ontology_path).glob("*.owl")) + list(
                Path(ontology_path).glob("*.ttl")
            )
            if not ontology_files:
                raise FileNotFoundError(f"No .owl or .ttl files found in directory {ontology_path}")
            ontology_path = [str(f) for f in ontology_files]

        if isinstance(ontology_path, list):
            # Load multiple ontologies and create a master ontology that imports them
            if load:
                self.ontology = SyncOntology("http://example.org/master.owl", load=False)
                # Copy all source ontologies into a temporary directory
                dt = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                temp_directory = Path(f"temp_ontology_imports_{dt}")
                temp_directory.mkdir(parents=True, exist_ok=True)
                try:
                    for path in ontology_path:
                        path = Path(path)
                        if not path.exists():
                            raise FileNotFoundError(f"Ontology file not found at {path}")
                        dest = temp_directory / path.name
                        # If it is .owl, copy it
                        # if it is .ttl, we need to serialize it to rdf/xml first
                        # because owlapi cannot read ttl with AutoIRIMapper
                        if path.suffix == ".owl" or path.suffix == ".xml":
                            shutil.copy(path, dest)
                            # Grab prefixes here
                            g = rdflib.Graph()
                            g.parse(str(path), format="xml")
                            for prefix, namespace in g.namespaces():
                                if (
                                    prefix != self.default_prefix
                                    and prefix != self.documentation_prefix
                                ):
                                    prefixes[prefix] = str(namespace)
                        elif path.suffix == ".ttl":
                            g = rdflib.Graph()
                            g.parse(str(path), format="turtle")
                            # Grab prefixes here
                            for prefix, namespace in g.namespaces():
                                if (
                                    prefix != self.default_prefix
                                    and prefix != self.documentation_prefix
                                ):
                                    logger.info(
                                        f"Found prefix {prefix} with namespace {namespace} in {path}"
                                    )
                                    if prefix in prefixes:
                                        logger.warning(
                                            f"Prefix {prefix} already exists with namespace {prefixes[prefix]}. Overwriting with {namespace}."
                                        )
                                    prefixes[prefix] = str(namespace)
                                else:
                                    logger.info(
                                        f"Skipping prefix `{prefix}` with namespace {namespace} in {path}"
                                    )

                            # For some reason the serialization doesn't include the ontology id
                            # We need to add it manually
                            # search for s rdf:type owl:Ontology in the graph
                            ontology_iri = None
                            for s in g.subjects(rdflib.RDF.type, rdflib.OWL.Ontology):
                                ontology_iri = s
                                break
                            if ontology_iri is None:
                                # If not found, we can use the default namespace
                                ontology_iri = rdflib.URIRef(self.default_namespace.strip("#"))
                            o = RdflibOntology(identifier=ontology_iri, graph=g)

                            g.serialize(str(dest.with_suffix(".xml")), format="pretty-xml")
                        else:
                            raise ValueError(
                                f"Ontology file {path} must be .owl or .ttl, but got {path.suffix}"
                            )
                    # Use the Java-side AutoIRIMapper to automatically map the copied ontologies
                    j_manager = self.ontology.owlapi_ontology.getOWLOntologyManager()
                    # Java file and set
                    from java.io import File

                    # OWLOntologyManager
                    from org.semanticweb.owlapi.model import AddImport
                    from org.semanticweb.owlapi.util import AutoIRIMapper

                    uri = str(temp_directory.absolute())
                    print(f"Temporary directory for ontology imports: {uri}")

                    j_folder_file = File(uri)
                    # Check if it exists on Java-side
                    j_exists = j_folder_file.exists()
                    print(f"Java-side check if folder exists: {j_exists}")
                    # Check its content on Java-side
                    j_list_files = j_folder_file.listFiles()
                    print(
                        f"Java-side list of files in folder: {[f.getName() for f in j_list_files]}"
                    )
                    j_mapper = AutoIRIMapper(j_folder_file, False)
                    j_mapper_ext = j_mapper.getFileExtensions()
                    # What are the current file extensions?
                    # It should contain OWL by default
                    print(j_mapper_ext)
                    # Note: we are getting a hashset of IRI, not Optional<IRI>
                    # So we don't need to use the methods isPresent() or get() on the IRI objects
                    j_ontology_iris = j_mapper.getOntologyIRIs()
                    print(type(j_ontology_iris))
                    print(len(j_ontology_iris))
                    print("Found ontology IRIs from AutoIRIMapper: ", j_ontology_iris)

                    j_manager.addIRIMapper(j_mapper)

                    # Now use these ontology iris to do the import
                    j_manager = self.ontology.owlapi_ontology.getOWLOntologyManager()
                    j_data_factory = j_manager.getOWLDataFactory()
                    for j_iri in j_ontology_iris:
                        print("Importing ontology with IRI: ", j_iri)
                        j_import_declaration = j_data_factory.getOWLImportsDeclaration(j_iri)

                        # What we need to do is the following:
                        # Load the ontology being imported into the manager
                        # Then add the import declaration to the target ontology
                        # We cannot load it directly from the iri because everything is local
                        # Instead we will try to find the corresponding file

                        j_document_iri = j_mapper.getDocumentIRI(j_iri)
                        print("Document IRI for ontology IRI: ", j_document_iri)

                        # Load it if it doesn't already exist
                        if not j_manager.contains(j_iri):
                            j_manager.loadOntology(j_document_iri)

                        j_manager.applyChange(
                            AddImport(self.ontology.owlapi_ontology, j_import_declaration)
                        )

                except Exception as e:
                    # Clean up the temporary directory
                    shutil.rmtree(temp_directory)
                    raise e
                finally:
                    # Clean up the temporary directory
                    if temp_directory.exists():
                        shutil.rmtree(temp_directory)

            else:
                # Shouldn't happen
                raise ValueError(
                    "Cannot initialize ontology with multiple paths without loading. Please set load=True."
                )
            self.path = ontology_path[0]
        else:
            # Load single ontology file normally
            if isinstance(ontology_path, str) and load:
                ontology_path = Path(ontology_path)
                if not ontology_path.exists() and load:
                    raise FileNotFoundError(f"Ontology file not found at {ontology_path}")
            self.ontology = SyncOntology(str(ontology_path), load=load)
            self.path = ontology_path
        if self.default_prefix is not None:
            self.declare_prefix(self.default_prefix, self.default_namespace)
        self.declare_prefix(self.documentation_prefix, self.documentation_namespace)
        # Declare the remaining prefixes from the loaded ontologies
        for prefix, namespace in prefixes.items():
            if prefix != self.default_prefix and prefix != self.documentation_prefix:
                self.declare_prefix(prefix, namespace)

    def reset_ontology(self):
        """Reset the ontology to its initial state (potentially empty)."""
        if self.initial_ontology_path:
            self.initialize_ontology(self.initial_ontology_path, load=True)
        else:
            self.ontology = SyncOntology(str(self.path), load=False)
            self.declare_prefix(self.documentation_prefix, self.documentation_namespace)

    def declare_prefix(self, prefix: str, namespace: str) -> None:
        """Declare a prefix for the ontology. Many namespaces can be used in an ontology at once.

        Args:
            prefix (str): The prefix to declare (without the colon). E.g., "ex" for "ex:MyClass".
            namespace (str): The namespace associated with the prefix. E.g., "http://example.org/ontology#".
        """
        self._check_ontology_initialized()
        if prefix in self.prefixes:
            if self.prefixes[prefix] != namespace:
                logger.warning(
                    f"Prefix '{prefix}' is already declared with namespace '{self.prefixes[prefix]}'. Overwriting with new namespace '{namespace}'."
                )
        self.ontology.set_prefix(prefix, namespace)
        self.prefixes[prefix] = namespace

    def _check_namespace(self, str):
        if not str or str[-1] not in ("/", ":", "#"):
            raise ValueError(
                "Namespace should end with /, :, or #. Are you saving a file? - then set is_file_path=True to overcome this assertion."
            )
        # No whitespace
        if " " in str:
            raise ValueError("Namespace should not contain whitespace.")

    def _declare_class(
        self,
        class_name: str,
        namespace: str | None = None,
        label: str | None = None,
        comment: str | None = None,
        documentation: str | None = None,
    ) -> OWLClass:
        self._check_ontology_initialized()
        if namespace is None:
            namespace = self.default_namespace
        self._check_namespace(namespace)
        owl_class = OWLClass(IRI(namespace=namespace, remainder=class_name))

        if self.ontology.contains_object_property_in_signature(owl_class.iri):
            raise ValueError(
                f"The class {owl_class.iri} already exists as an object property in the ontology and cannot be declared again."
            )
        if self.ontology.contains_data_property_in_signature(owl_class.iri):
            raise ValueError(
                f"The class {owl_class.iri} already exists as a data property in the ontology and cannot be declared again."
            )
        if self.ontology.contains_individual_in_signature(owl_class.iri):
            if not self.allow_iri_punning:
                raise ValueError(
                    f"The class {owl_class.iri} already exists as an individual in the ontology and cannot be declared again."
                )
            else:
                logger.warning(
                    f"The class {owl_class.iri} already exists as an individual in the ontology. IRI punning is allowed, so the class will be declared, but this may lead to confusion."
                )
                pass

        declare_and_define_entity(self.ontology, owl_class, label, comment)
        if documentation:
            # Add an annotation property `docs:documentation` to the class with the documentation string
            self.ontology.add_axiom(
                OWLAnnotationAssertionAxiom(
                    subject=owl_class.iri,
                    annotation=OWLAnnotation(
                        property=self.docs_annotation_property,
                        value=OWLLiteral(documentation, StringOWLDatatype),
                    ),
                )
            )
        return owl_class

    def declare_class(
        self,
        class_name: str,
        namespace: str | None = None,
        label: str | None = None,
        comment: str | None = None,
        documentation: str | None = None,
    ) -> OWLClass:
        """Declare a new class in the ontology.

        Args:
            class_name (str): The local name of the class (without the namespace). E.g., "MyClass" for "ex:MyClass". It is the IRI remainder (after the namespace) of the class, and therefore cannot contain whitespace.
            namespace (Optional[str]): The namespace for the class. If None, the default namespace of the ontology manager is used. E.g., "http://example.org/ontology#". It should end with /, :, or #.
            label (Optional[str]): An optional human-readable label for the class.
            comment (Optional[str]): An optional human-readable comment for the class, which serves as a description or definition for the class.
            documentation (Optional[str]): An optional human-readable documentation for the class, which can be used to provide additional information or context about the class (e.g., if it is deprecated, or is part of an ontology design pattern). This will be stored in a separate documentation namespace.

        Returns:
            The OWLClass object that was declared in the ontology.
        """
        # if class_name contains whitespace, raise ValueError
        if " " in class_name:
            raise ValueError(
                f"Class name '{class_name}' contains whitespace. Class names cannot contain whitespace."
            )
        return self._declare_class(class_name, namespace, label, comment, documentation)

    def declare_object_property(
        self,
        property_name: str,
        namespace: str | None = None,
        label: str | None = None,
        comment: str | None = None,
        documentation: str | None = None,
    ) -> OWLObjectProperty:
        """Declare a new object property in the ontology.

        Args:
            property_name (str): The local name of the object property (without the namespace). E.g., "hasPart" for "ex:hasPart". It is the IRI remainder (after the namespace) of the object property, and therefore cannot contain whitespace.
            namespace (Optional[str]): The namespace for the object property. If None, the default namespace of the ontology manager is used. E.g., "http://example.org/ontology#". It should end with /, :, or #.
            label (Optional[str]): An optional human-readable label for the object property.
            comment (Optional[str]): An optional human-readable comment for the object property, which serves as a description or definition for the object property.
            documentation (Optional[str]): An optional human-readable documentation for the object property, which can be used to provide additional information or context about the object property (e.g., if it is deprecated, or is part of an ontology design pattern). This will be stored in a separate documentation namespace.

        Returns:
            The OWLObjectProperty object that was declared in the ontology.
        """
        if " " in property_name:
            raise ValueError(
                f"Object property name '{property_name}' contains whitespace. Object property names cannot contain whitespace."
            )
        if namespace is None:
            namespace = self.default_namespace
        self._check_namespace(namespace)
        self._check_ontology_initialized()
        owl_object_property = OWLObjectProperty(IRI(namespace=namespace, remainder=property_name))

        if self.ontology.contains_class_in_signature(owl_object_property.iri):
            raise ValueError(
                f"The IRI {owl_object_property.iri} is already used by a class in the ontology, and IRI punning between class and object property is not allowed."
            )
        if self.ontology.contains_data_property_in_signature(owl_object_property.iri):
            raise ValueError(
                f"The IRI {owl_object_property.iri} is already used by a data property in the ontology, and IRI punning between data property and object property is not allowed."
            )
        if self.ontology.contains_individual_in_signature(owl_object_property.iri):
            raise ValueError(
                f"The IRI {owl_object_property.iri} is already used by an individual in the ontology, and IRI punning between individual and object property is not allowed."
            )

        declare_and_define_entity(self.ontology, owl_object_property, label, comment)
        if documentation:
            # Add an annotation property `docs:documentation` to the object property with the documentation string
            self.ontology.add_axiom(
                OWLAnnotationAssertionAxiom(
                    subject=owl_object_property.iri,
                    annotation=OWLAnnotation(
                        property=self.docs_annotation_property,
                        value=OWLLiteral(documentation, StringOWLDatatype),
                    ),
                )
            )
        return owl_object_property

    def declare_datatype_property(
        self,
        property_name: str,
        namespace: str | None = None,
        label: str | None = None,
        comment: str | None = None,
        documentation: str | None = None,
    ) -> OWLDataProperty:
        """Declare a new datatype property in the ontology.

        Args:
            property_name (str): The local name of the data property (without the namespace). E.g., "hasAge" for "ex:hasAge". It is the IRI remainder (after the namespace) of the data property, and therefore cannot contain whitespace.
            namespace (Optional[str]): The namespace for the data property. If None, the default namespace of the ontology manager is used. E.g., "http://example.org/ontology#". It should end with /, :, or #.
            label (Optional[str]): An optional human-readable label for the data property.
            comment (Optional[str]): An optional human-readable comment for the data property, which serves as a description or definition for the data property.
            documentation (Optional[str]): An optional human-readable documentation for the data property, which can be used to provide additional information or context about the data property (e.g., if it is deprecated, or is part of an ontology design pattern). This will be stored in a separate documentation namespace.

        Returns:
            The OWLDataProperty object that was declared in the ontology.
        """
        if " " in property_name:
            raise ValueError(
                f"Data property name '{property_name}' contains whitespace. Data property names cannot contain whitespace."
            )
        if namespace is None:
            namespace = self.default_namespace
        self._check_namespace(namespace)
        self._check_ontology_initialized()
        owl_data_property = OWLDataProperty(IRI(namespace=namespace, remainder=property_name))

        # check if the IRI is not already used by a class, an object property or a datatype property
        # if owl_data_property.iri.as_str() in set(
        #     [ent.iri.as_str() for ent in self.ontology.classes_in_signature()]
        # ):
        if self.ontology.contains_class_in_signature(owl_data_property.iri):
            raise ValueError(
                f"The IRI {owl_data_property.iri} is already used by a class in the ontology, and IRI punning between class and data property is not allowed."
            )
        if self.ontology.contains_object_property_in_signature(owl_data_property.iri):
            raise ValueError(
                f"The IRI {owl_data_property.iri} is already used by an object property in the ontology, and IRI punning between object property and data property is not allowed."
            )
        if self.ontology.contains_individual_in_signature(owl_data_property.iri):
            raise ValueError(
                f"The IRI {owl_data_property.iri} is already used by an individual in the ontology, and IRI punning between individual and data property is not allowed."
            )

        declare_and_define_entity(self.ontology, owl_data_property, label, comment)
        if documentation:
            # Add an annotation property `docs:documentation` to the data property with the documentation string
            self.ontology.add_axiom(
                OWLAnnotationAssertionAxiom(
                    subject=owl_data_property.iri,
                    annotation=OWLAnnotation(
                        property=self.docs_annotation_property,
                        value=OWLLiteral(documentation, StringOWLDatatype),
                    ),
                )
            )
        return owl_data_property

    def declare_named_individual(
        self,
        named_individual_name: str,
        namespace: str | None = None,
        label: str | None = None,
        comment: str | None = None,
        documentation: str | None = None,
    ) -> OWLNamedIndividual:
        """Declare a new named individual in the ontology. It is recommended to only declare individuals that are important for the ontology, and not to declare every individual in the domain.

        Args:
            named_individual_name (str): The local name of the individual (without the namespace). E.g., "JohnDoe" for "ex:JohnDoe". It is the IRI remainder (after the namespace) of the named individual, and therefore cannot contain whitespace.
            namespace (Optional[str]): The namespace for the individual. If None, the default namespace of the ontology manager is used. E.g., "http://example.org/ontology#". It should end with /, :, or #.
            label (Optional[str]): An optional human-readable label for the individual.
            comment (Optional[str]): An optional human-readable comment for the individual, which serves as a description or definition for the individual.
            documentation (Optional[str]): An optional human-readable documentation for the individual, which can be used to provide additional information or context about the individual (e.g., if it is deprecated, or is part of an ontology design pattern). This will be stored in a separate documentation namespace.

        Returns:
            The OWLNamedIndividual object that was declared in the ontology.
        """
        if " " in named_individual_name:
            raise ValueError(
                f"Named individual name '{named_individual_name}' contains whitespace. Named individual names cannot contain whitespace."
            )
        if namespace is None:
            namespace = self.default_namespace
        self._check_namespace(namespace)
        self._check_ontology_initialized()
        owl_individual = OWLNamedIndividual(
            IRI(namespace=namespace, remainder=named_individual_name)
        )

        # check if the IRI is not already used by a class, an object property or a datatype property
        # if owl_individual.iri.as_str() in set(
        #     [ent.iri.as_str() for ent in self.ontology.classes_in_signature()]
        # ):
        if self.ontology.contains_class_in_signature(owl_individual.iri):
            if not self.allow_iri_punning:
                raise ValueError(
                    f"The IRI {owl_individual.iri} is already used by a class in the ontology, and IRI punning between class and individual is not allowed."
                )
            else:
                pass
        # if owl_individual.iri.as_str() in set(
        #     [ent.iri.as_str() for ent in self.ontology.object_properties_in_signature()]
        # ):
        if self.ontology.contains_object_property_in_signature(owl_individual.iri):
            raise ValueError(
                f"The IRI {owl_individual.iri} is already used by an object property in the ontology, and IRI punning between object property and individual is not allowed."
            )
        # if owl_individual.iri.as_str() in set(
        #     [ent.iri.as_str() for ent in self.ontology.data_properties_in_signature()]
        # ):
        if self.ontology.contains_data_property_in_signature(owl_individual.iri):
            raise ValueError(
                f"The IRI {owl_individual.iri} is already used by a data property in the ontology, and IRI punning between data property and individual is not allowed."
            )
        declare_and_define_entity(self.ontology, owl_individual, label, comment)
        if documentation:
            # Add an annotation property `docs:documentation` to the individual with the documentation string
            self.ontology.add_axiom(
                OWLAnnotationAssertionAxiom(
                    subject=owl_individual.iri,
                    annotation=OWLAnnotation(
                        property=self.docs_annotation_property,
                        value=OWLLiteral(documentation, StringOWLDatatype),
                    ),
                )
            )
        return owl_individual

    def delete_entity(self, entity: OWLEntity) -> None:
        """Delete an entity (class, object property, data property, or named individual) from the ontology.

        Args:
            entity: An OWLEntity (e.g., OWLClass, OWLObjectProperty, OWLDataProperty, OWLNamedIndividual) to be deleted from the ontology.
        """
        self._check_ontology_initialized()
        if not isinstance(entity, OWLEntity):
            raise TypeError(
                f"Expected entity to be an instance of OWLEntity (OWLClass, OWLObjectProperty, OWLDataProperty, OWLNamedIndividual), got {type(entity).__name__} instead ({entity!r})."
            )

        if isinstance(entity, OWLClass):
            # Check if the class is owl:Thing or owl:Nothing
            if entity == OWLThing or entity == OWLNothing:
                raise ValueError("Cannot delete reserved classes owl:Thing or owl:Nothing.")
            elif entity not in set(self.ontology.classes_in_signature()):
                raise ValueError(
                    f"The class {entity} does not exist in the ontology and cannot be deleted."
                )
        if isinstance(entity, OWLObjectProperty):
            # Check if the object property is owl:topObjectProperty or owl:bottomObjectProperty
            if entity == OWLTopObjectProperty or entity == OWLBottomObjectProperty:
                raise ValueError(
                    "Cannot delete reserved object properties owl:topObjectProperty or owl:bottomObjectProperty."
                )
            elif entity not in set(self.ontology.object_properties_in_signature()):
                raise ValueError(
                    f"The object property {entity} does not exist in the ontology and cannot be deleted."
                )
        if isinstance(entity, OWLDataProperty):
            # Check if the data property is owl:topDataProperty or owl:bottomDataProperty
            if entity == OWLTopDataProperty or entity == OWLBottomDataProperty:
                raise ValueError(
                    "Cannot delete reserved data properties owl:topDataProperty or owl:bottomDataProperty."
                )
            elif entity not in set(self.ontology.data_properties_in_signature()):
                raise ValueError(
                    f"The data property {entity} does not exist in the ontology and cannot be deleted."
                )
        if isinstance(entity, OWLNamedIndividual):
            if entity not in set(self.ontology.individuals_in_signature()):
                raise ValueError(
                    f"The named individual {entity} does not exist in the ontology and cannot be deleted."
                )

        # We have to go through JVM to remove the entity, as owlapy does not yet provide a method for it
        # TODO: Update as soon as owlapy provides a method to remove an entity directly
        # Assume that jvm is on
        from jpype import JClass

        j_mapper = self.ontology.mapper
        j_owl_entity_remover = JClass("org.semanticweb.owlapi.model.OWLEntityRemover")(
            self.ontology.owlapi_ontology
        )
        j_entity = j_mapper.map_(entity)
        j_entity.accept(j_owl_entity_remover)
        j_manager = self.ontology.owlapi_manager
        j_manager.applyChanges(j_owl_entity_remover.getChanges())

    def _check_iri_punning(self, entity: OWLEntity):
        """Check if the given entity is being used in a way that violates IRI punning rules.

        Args:
            entity: An OWLEntity (e.g., OWLClass, OWLObjectProperty, OWLDataProperty, OWLNamedIndividual) to be checked for IRI punning violations.
        """
        self._check_ontology_initialized()
        if not isinstance(entity, OWLEntity):
            raise TypeError(
                f"Expected entity to be an instance of OWLEntity (OWLClass, OWLObjectProperty, OWLDataProperty, OWLNamedIndividual), got {type(entity).__name__} instead ({entity!r})."
            )
        # Check if the entity is being used as a class and an individual
        if isinstance(entity, OWLClass):
            if entity in set(self.ontology.individuals_in_signature()):
                if not self.allow_iri_punning:
                    raise ValueError(
                        f"The entity {entity} is declared as a named individual in the ontology, but is being used as a class."
                    )
                else:
                    # TODO: Log a warning that IRI punning is being used
                    pass
            elif entity in set(self.ontology.object_properties_in_signature()):
                raise ValueError(
                    f"The entity {entity} is declared as an object property in the ontology, but is being used as a class."
                )
            elif entity in set(self.ontology.data_properties_in_signature()):
                raise ValueError(
                    f"The entity {entity} is declared as a data property in the ontology, but is being used as a class."
                )
        # The other way around
        if isinstance(entity, OWLNamedIndividual):
            if entity in set(self.ontology.classes_in_signature()):
                if not self.allow_iri_punning:
                    raise ValueError(
                        f"The entity {entity} is declared as a class in the ontology, but is being used as a named individual."
                    )
                else:
                    # TODO: Log a warning that IRI punning is being used
                    pass
            elif entity in set(self.ontology.object_properties_in_signature()):
                raise ValueError(
                    f"The entity {entity} is declared as an object property in the ontology, but is being used as a named individual."
                )
            elif entity in set(self.ontology.data_properties_in_signature()):
                raise ValueError(
                    f"The entity {entity} is declared as a data property in the ontology, but is being used as a named individual."
                )

        # Check if the entity is being used as an object property and a data property
        if isinstance(entity, OWLObjectProperty):
            if entity in set(self.ontology.data_properties_in_signature()):
                raise ValueError(
                    f"The entity {entity} is declared as a data property in the ontology, but is being used as an object property."
                )
            elif entity in set(self.ontology.classes_in_signature()):
                raise ValueError(
                    f"The entity {entity} is declared as a class in the ontology, but is being used as an object property."
                )
            elif entity in set(self.ontology.individuals_in_signature()):
                raise ValueError(
                    f"The entity {entity} is declared as a named individual in the ontology, but is being used as an object property."
                )
        # Check if the entity is being used as a data property and an object property
        if isinstance(entity, OWLDataProperty):
            if entity in set(self.ontology.object_properties_in_signature()):
                raise ValueError(
                    f"The entity {entity} is declared as an object property in the ontology, but is being used as a data property."
                )
            elif entity in set(self.ontology.classes_in_signature()):
                raise ValueError(
                    f"The entity {entity} is declared as a class in the ontology, but is being used as a data property."
                )
            elif entity in set(self.ontology.individuals_in_signature()):
                raise ValueError(
                    f"The entity {entity} is declared as a named individual in the ontology, but is being used as a data property."
                )

    def add_axiom(self, axiom: OWLAxiom) -> None:
        """Add an axiom to the ontology. Note that all entities in the axiom must already exist in the ontology.

        If they do not, you must declare them first using declare_class(), declare_object_property(), declare_datatype_property(), or declare_named_individual().

        Args:
            axiom: An OWL axiom (e.g., OWLSubClassOfAxiom, OWLObjectPropertyAssertionAxiom, etc.) to be added to the ontology.
        """
        self._check_ontology_initialized()
        # Check for conflicts?
        # Verify that all entities exist in the ontology
        entities = axiom.signature()
        for entity in entities:
            if isinstance(entity, OWLClass):
                if entity not in {
                    OWLThing,
                    OWLNothing,
                } and not self.ontology.contains_class_in_signature(
                    entity, include_imports_closure=True
                ):
                    raise ValueError(
                        f"The class {entity} does not exist in the ontology ({self.name}). Please declare it before adding the axiom."
                    )
            elif isinstance(entity, OWLObjectProperty):
                if entity not in {
                    OWLTopObjectProperty,
                    OWLBottomObjectProperty,
                } and not self.ontology.contains_object_property_in_signature(
                    entity, include_imports_closure=True
                ):
                    raise ValueError(
                        f"The object property {entity} does not exist in the ontology ({self.name}). Please declare it before adding the axiom."
                    )
            elif isinstance(entity, OWLDataProperty):
                if entity not in {
                    OWLTopDataProperty,
                    OWLBottomDataProperty,
                } and not self.ontology.contains_data_property_in_signature(
                    entity, include_imports_closure=True
                ):
                    raise ValueError(
                        f"The data property {entity} does not exist in the ontology ({self.name}). Please declare it before adding the axiom."
                    )
            elif isinstance(entity, OWLNamedIndividual):
                if not self.ontology.contains_individual_in_signature(
                    entity, include_imports_closure=True
                ):
                    raise ValueError(
                        f"The named individual {entity} does not exist in the ontology ({self.name}). Please declare it before adding the axiom."
                    )
        self.ontology.add_axiom(axiom)

    def delete_axiom(self, axiom: OWLAxiom) -> None:
        """Delete an axiom from the ontology.

        Args:
            axiom: An OWL axiom (e.g., OWLSubClassOfAxiom, OWLObjectPropertyAssertionAxiom, etc.) to be deleted from the ontology.
        """
        self._check_ontology_initialized()
        self.ontology.remove_axiom(axiom)

    def replace_axiom(self, old_axiom: OWLAxiom, new_axiom: OWLAxiom) -> None:
        """Replace an existing axiom in the ontology with a new axiom.

        Args:
            old_axiom: The existing OWL axiom to be replaced.
            new_axiom: The new OWL axiom to replace the old one.
        """
        self._check_ontology_initialized()
        self.ontology.remove_axiom(old_axiom)
        self.ontology.add_axiom(new_axiom)

    def save_ontology(self, output_path: Path | None = None, format: str = "turtle") -> None:
        """Save the ontology to a file in the specified format.

        Args:
            output_path (Optional[Path]): The path to save the ontology. If None, uses the original path.
            format (str): The format to save the ontology in. Defaults to "turtle". Other options include "rdfxml", "functional", etc.
        """
        self._check_ontology_initialized()
        if output_path is None:
            if self.path is None:
                raise ValueError("Output path is not specified and original path is not set.")
            output_path = self.path
        self.ontology.save(path=str(output_path), document_format=format)

    def view(self) -> str:
        """Render the ontology in Turtle format and return it as a string.

        Returns:
            A string representation of the ontology in the specified format.
        """
        self.save_ontology(output_path=self.output_path, format="turtle")
        with open(self.output_path) as f:
            output = f.read()
        return output

    # Note: the reasoner can be re-used
    # so don't close it right away if you want to use it again
    def check_consistency(
        self, close_reasoner: bool = True, timeout=100
    ) -> tuple[bool, SyncReasoner]:
        """Check whether or not the ontology is consistent using a reasoner.

        Returns:
            True if the ontology is consistent, False otherwise.
        """
        self._check_ontology_initialized()
        reasoner = SyncReasoner(self.ontology, reasoner=self.reasoner_name)
        try:
            is_consistent = reasoner.has_consistent_ontology(timeout=timeout)
        except TimeoutError as e:
            logger.error(
                f"Reasoner timed out while checking consistency of ontology {self.name}. Consider simplifying the ontology (e.g., downgrade to SHOIQ or EL++ by removing property chains, reflexive/irreflexive/asymmetric flags, property disjointness)."
            )
            raise e
        if close_reasoner:
            reasoner.close()
        return is_consistent, reasoner

    def check_unsatisfiable_classes(
        self, timeout: int = 100, close_reasoner: bool = True
    ) -> tuple[list[OWLClass], SyncReasoner]:
        """Check for unsatisfiable classes in the ontology using a reasoner.

        Args:
            timeout (int): The maximum time (in seconds) to wait for the reasoner to complete. Defaults to 100 seconds.
            close_reasoner (bool): Whether to close the reasoner after checking. Defaults to True.

        Returns:
            A list of unsatisfiable OWL classes in the ontology and the reasoner used.
        """
        self._check_ontology_initialized()
        reasoner = SyncReasoner(self.ontology, reasoner=self.reasoner_name)
        try:
            unsatisfiable_classes = set(reasoner.unsatisfiable_classes(timeout=timeout))
        except TimeoutError as e:
            logger.error(
                f"Reasoner timed out while checking unsatisfiable classes of ontology {self.name}. Consider simplifying the ontology (e.g., downgrade to SHOIQ or EL++ by removing property chains, reflexive/irreflexive/asymmetric flags, property disjointness)."
            )
            raise e
        if OWLNothing in unsatisfiable_classes:
            unsatisfiable_classes.remove(OWLNothing)
        unsatisfiable_classes = list(unsatisfiable_classes)
        if close_reasoner:
            reasoner.close()
        return unsatisfiable_classes, reasoner

    def _classes_with_import_closure(
        self, classes_set: set[OWLClass], seen_ontologies: set[str]
    ) -> set[OWLClass]:
        """Get all classes in the ontology, including those from imported ontologies.

        Args:
            classes_set (Set[OWLClass]): A set of OWLClass objects representing classes in the ontology.
            seen_ontologies (Set[str]): A set of ontology IRIs that have already been processed to avoid infinite recursion.

        Returns:
            A set of OWLClass objects representing all classes in the ontology, including those from imported ontologies.
        """
        self._check_ontology_initialized()
        # We don't rely on the built-in signature method, we manually
        # and recursively go through the imported ontology managers
        seen_ontologies.add(self.name)
        classes_set.update(set(self.classes(False)))
        if len(self.imports) == 0:
            return classes_set
        for imported_ontology_manager in self.imports.values():
            if imported_ontology_manager.name not in seen_ontologies:
                classes_set = imported_ontology_manager._classes_with_import_closure(
                    classes_set, seen_ontologies
                )
        return classes_set

    def classes(self, include_imports: bool = False) -> list[OWLClass]:
        """Get all classes in the ontology.

        Returns:
            A list of OWLClass objects representing all classes in the ontology.
        """
        self._check_ontology_initialized()
        if include_imports:
            # We need to get the OWLClass objects from the get_signature method
            # owl_entities = self.ontology.get_signature(
            #     include_imports_closure=include_imports
            # )
            # classes = [
            #     entity for entity in owl_entities if isinstance(entity, OWLClass)
            # ]
            # return classes
            # classes_set = set()
            # seen_ontologies = set()
            # classes_set = self._classes_with_import_closure(
            #     classes_set, seen_ontologies
            # )
            # return list(classes_set)
            # print("Getting classes with import closure using OWLAPI...")
            return list(
                self.ontology.mapper.map_(
                    self.ontology.owlapi_ontology.getClassesInSignature(
                        self.ontology._get_imports_enum(include_imports)
                    )
                )
            )
        return list(self.ontology.classes_in_signature())

    def _object_properties_with_import_closure(
        self, object_properties_set: set[OWLObjectProperty], seen_ontologies: set[str]
    ) -> set[OWLObjectProperty]:
        """Get all object properties in the ontology, including those from imported ontologies.

        Args:
            object_properties_set (Set[OWLObjectProperty]): A set of OWLObjectProperty objects representing object properties in the ontology.
            seen_ontologies (Set[str]): A set of ontology IRIs that have already been processed to avoid infinite recursion.

        Returns:
            A set of OWLObjectProperty objects representing all object properties in the ontology, including those from imported ontologies.
        """
        self._check_ontology_initialized()
        seen_ontologies.add(self.name)
        object_properties_set.update(set(self.object_properties(False)))
        if len(self.imports) == 0:
            return object_properties_set
        for imported_ontology_manager in self.imports.values():
            if imported_ontology_manager.name not in seen_ontologies:
                object_properties_set = (
                    imported_ontology_manager._object_properties_with_import_closure(
                        object_properties_set, seen_ontologies
                    )
                )
        return object_properties_set

    def object_properties(self, include_imports: bool = False) -> list[OWLObjectProperty]:
        """Get all object properties in the ontology.

        Returns:
            A list of OWLObjectProperty objects representing all object properties in the ontology.
        """
        self._check_ontology_initialized()
        if include_imports:
            # object_properties_set = set()
            # seen_ontologies = set()
            # object_properties_set = self._object_properties_with_import_closure(
            #     object_properties_set, seen_ontologies
            # )
            # return list(object_properties_set)
            # print("Getting object properties with import closure using OWLAPI...")
            return list(
                self.ontology.mapper.map_(
                    self.ontology.owlapi_ontology.getObjectPropertiesInSignature(
                        self.ontology._get_imports_enum(include_imports)
                    )
                )
            )
        return list(self.ontology.object_properties_in_signature())

    def _data_properties_with_import_closure(
        self, data_properties_set: set[OWLDataProperty], seen_ontologies: set[str]
    ) -> set[OWLDataProperty]:
        """Get all data properties in the ontology, including those from imported ontologies.

        Args:
            data_properties_set (Set[OWLDataProperty]): A set of OWLDataProperty objects representing data properties in the ontology.
            seen_ontologies (Set[str]): A set of ontology IRIs that have already been processed to avoid infinite recursion.

        Returns:
            A set of OWLDataProperty objects representing all data properties in the ontology, including those from imported ontologies.
        """
        self._check_ontology_initialized()
        seen_ontologies.add(self.name)
        data_properties_set.update(set(self.data_properties(False)))
        if len(self.imports) == 0:
            return data_properties_set
        for imported_ontology_manager in self.imports.values():
            if imported_ontology_manager.name not in seen_ontologies:
                data_properties_set = (
                    imported_ontology_manager._data_properties_with_import_closure(
                        data_properties_set, seen_ontologies
                    )
                )
        return data_properties_set

    def data_properties(self, include_imports: bool = False) -> list[OWLDataProperty]:
        """Get all data properties in the ontology.

        Returns:
            A list of OWLDataProperty objects representing all data properties in the ontology.
        """
        self._check_ontology_initialized()
        if include_imports:
            # data_properties_set = set()
            # seen_ontologies = set()
            # data_properties_set = self._data_properties_with_import_closure(
            #     data_properties_set, seen_ontologies
            # )
            # return list(data_properties_set)
            # print("Getting data properties with import closure using OWLAPI...")
            return list(
                self.ontology.mapper.map_(
                    self.ontology.owlapi_ontology.getDataPropertiesInSignature(
                        self.ontology._get_imports_enum(include_imports)
                    )
                )
            )
        return list(self.ontology.data_properties_in_signature())

    def _named_individuals_with_import_closure(
        self, named_individuals_set: set[OWLNamedIndividual], seen_ontologies: set[str]
    ) -> set[OWLNamedIndividual]:
        """Get all named individuals in the ontology, including those from imported ontologies.

        Args:
            named_individuals_set (Set[OWLNamedIndividual]): A set of OWLNamedIndividual objects representing named individuals in the ontology.
            seen_ontologies (Set[str]): A set of ontology IRIs that have already been processed to avoid infinite recursion.

        Returns:
            A set of OWLNamedIndividual objects representing all named individuals in the ontology, including those from imported ontologies.
        """
        self._check_ontology_initialized()
        seen_ontologies.add(self.name)
        named_individuals_set.update(set(self.named_individuals(False)))
        if len(self.imports) == 0:
            return named_individuals_set
        for imported_ontology_manager in self.imports.values():
            if imported_ontology_manager.name not in seen_ontologies:
                named_individuals_set = (
                    imported_ontology_manager._named_individuals_with_import_closure(
                        named_individuals_set, seen_ontologies
                    )
                )
        return named_individuals_set

    def named_individuals(self, include_imports: bool = False) -> list[OWLNamedIndividual]:
        """Get all named individuals in the ontology.

        Returns:
            A list of OWLNamedIndividual objects representing all named individuals in the ontology.
        """
        self._check_ontology_initialized()
        if include_imports:
            # named_individuals_set = set()
            # seen_ontologies = set()
            # named_individuals_set = self._named_individuals_with_import_closure(
            #     named_individuals_set, seen_ontologies
            # )
            # return list(named_individuals_set)
            # print("Getting named individuals with import closure using OWLAPI...")
            return list(
                self.ontology.mapper.map_(
                    self.ontology.owlapi_ontology.getIndividualsInSignature(
                        self.ontology._get_imports_enum(include_imports)
                    )
                )
            )
        return list(self.ontology.individuals_in_signature())

    def _compute_class_taxonomic_depth(self) -> int:
        """Compute the class-wise taxonomic depth of the ontology, defined as the length of the longest path from owl:Thing to any leaf class.

        Returns:
            The taxonomic depth of the ontology as an integer.
        """
        self._check_ontology_initialized()
        max_depth = 0
        graph = nx.DiGraph()

        # Add all classes as nodes
        for cls in self.classes(include_imports=True):
            graph.add_node(cls)

        for ax in self.ontology.get_tbox_axioms():
            if isinstance(ax, OWLSubClassOfAxiom):
                subclass = ax.get_sub_class()
                superclass = ax.get_super_class()
                if (
                    isinstance(subclass, OWLClass)
                    and isinstance(superclass, OWLClass)
                    and subclass != OWLNothing
                    and superclass != OWLThing
                ):
                    graph.add_edge(superclass, subclass)
        # Any node currently without a parent is a child of owl:Thing
        graph.add_node(OWLThing)
        for node in graph.nodes():
            if graph.in_degree(node) == 0:
                graph.add_edge(OWLThing, node)

        # Use networkx to find all distances from owl:Thing to all other nodes
        lengths = nx.single_source_shortest_path_length(graph, OWLThing)
        for node, length in lengths.items():
            max_depth = max(max_depth, length)

        return max_depth

    def _compute_op_taxonomic_depth(self) -> int:
        """Compute the object property-wise taxonomic depth of the ontology, defined as the length of the longest path from owl:topObjectProperty to any leaf object property.

        Returns:
            The taxonomic depth of the ontology as an integer.
        """
        self._check_ontology_initialized()
        max_depth = 0
        graph = nx.DiGraph()

        # Add all object properties as nodes
        for op in self.object_properties(include_imports=True):
            graph.add_node(op)

        for ax in self.ontology.get_rbox_axioms():
            if isinstance(ax, OWLSubObjectPropertyOfAxiom):
                subproperty = ax.get_sub_property()
                superproperty = ax.get_super_property()
                if (
                    isinstance(subproperty, OWLObjectProperty)
                    and isinstance(superproperty, OWLObjectProperty)
                    and subproperty != OWLBottomObjectProperty
                    and superproperty != OWLTopObjectProperty
                ):
                    graph.add_edge(superproperty, subproperty)
        # Any node currently without a parent is a child of owl:topObjectProperty
        graph.add_node(OWLTopObjectProperty)
        for node in graph.nodes():
            if graph.in_degree(node) == 0:
                graph.add_edge(OWLTopObjectProperty, node)

        # Use networkx to find all distances from owl:topObjectProperty to all other nodes
        lengths = nx.single_source_shortest_path_length(graph, OWLTopObjectProperty)
        for node, length in lengths.items():
            max_depth = max(max_depth, length)

        return max_depth

    def statistics(self, include_imports: bool = False) -> dict[str, int]:
        """Get statistics about the ontology, including counts of classes, object properties, data properties, and named individuals.

        Returns:
            A dictionary containing counts of various entities in the ontology.
        """
        self._check_ontology_initialized()

        classes = set(self.classes(include_imports=include_imports))
        object_properties = set(self.object_properties(include_imports=include_imports))
        data_properties = set(self.data_properties(include_imports=include_imports))
        named_individuals = set(self.named_individuals(include_imports=include_imports))

        # Need a better way to check for import closure
        # Bypass individual entity listing methods
        # owl_entities = self.ontology.get_signature(
        #     include_imports_closure=include_imports
        # )
        # classes = set()
        # object_properties = set()
        # data_properties = set()
        # named_individuals = set()
        # for entity in owl_entities:
        #     if isinstance(entity, OWLClass):
        #         classes.add(entity)
        #     elif isinstance(entity, OWLObjectProperty):
        #         object_properties.add(entity)
        #     elif isinstance(entity, OWLDataProperty):
        #         data_properties.add(entity)
        #     elif isinstance(entity, OWLNamedIndividual):
        #         named_individuals.add(entity)

        non_superfluous_classes = set()
        non_superfluous_object_properties = set()
        non_superfluous_data_properties = set()
        non_superfluous_named_individuals = set()

        reserved = set(
            [
                OWLThing,
                OWLNothing,
                OWLTopObjectProperty,
                OWLBottomObjectProperty,
                OWLTopDataProperty,
                OWLBottomDataProperty,
            ]
        )

        class_is_axiomatically_well_defined = set()

        for ax in self.ontology.get_tbox_axioms():
            for entity in ax.signature():
                if isinstance(entity, OWLClass) and entity not in reserved:
                    non_superfluous_classes.add(entity)
                elif isinstance(entity, OWLObjectProperty) and entity not in reserved:
                    non_superfluous_object_properties.add(entity)
                elif isinstance(entity, OWLDataProperty) and entity not in reserved:
                    non_superfluous_data_properties.add(entity)
                elif isinstance(entity, OWLNamedIndividual) and entity not in reserved:
                    non_superfluous_named_individuals.add(entity)

                # Check if the entity is a class
                # and if the axiom is not simple
                axiom_is_simple = isinstance(
                    ax,
                    (
                        OWLObjectPropertyDomainAxiom,
                        OWLObjectPropertyRangeAxiom,
                        OWLDataPropertyDomainAxiom,
                        # We also exclude disjoint classes axioms
                        # since classes with disjoitness axioms
                        # are not yet as axiomatically characterized
                        OWLDisjointClassesAxiom,
                    ),
                ) or is_atomic_subsumption(ax)
                if not axiom_is_simple and isinstance(entity, OWLClass):
                    class_is_axiomatically_well_defined.add(entity)

        for ax in self.ontology.get_abox_axioms():
            for entity in ax.signature():
                if isinstance(entity, OWLClass) and entity not in reserved:
                    non_superfluous_classes.add(entity)
                elif isinstance(entity, OWLObjectProperty) and entity not in reserved:
                    non_superfluous_object_properties.add(entity)
                elif isinstance(entity, OWLDataProperty) and entity not in reserved:
                    non_superfluous_data_properties.add(entity)
                elif isinstance(entity, OWLNamedIndividual) and entity not in reserved:
                    non_superfluous_named_individuals.add(entity)
        for ax in self.ontology.get_rbox_axioms():
            for entity in ax.signature():
                if isinstance(entity, OWLClass) and entity not in reserved:
                    non_superfluous_classes.add(entity)
                elif isinstance(entity, OWLObjectProperty) and entity not in reserved:
                    non_superfluous_object_properties.add(entity)
                elif isinstance(entity, OWLDataProperty) and entity not in reserved:
                    non_superfluous_data_properties.add(entity)
                elif isinstance(entity, OWLNamedIndividual) and entity not in reserved:
                    non_superfluous_named_individuals.add(entity)
        for ax in self.ontology.general_class_axioms():
            for entity in ax.signature():
                if isinstance(entity, OWLClass) and entity not in reserved:
                    non_superfluous_classes.add(entity)
                elif isinstance(entity, OWLObjectProperty) and entity not in reserved:
                    non_superfluous_object_properties.add(entity)
                elif isinstance(entity, OWLDataProperty) and entity not in reserved:
                    non_superfluous_data_properties.add(entity)
                elif isinstance(entity, OWLNamedIndividual) and entity not in reserved:
                    non_superfluous_named_individuals.add(entity)

        # Count axioms
        t_box_axioms_count = len(list(self.ontology.get_tbox_axioms()))
        a_box_axioms_count = len(list(self.ontology.get_abox_axioms()))
        r_box_axioms_count = len(list(self.ontology.get_rbox_axioms()))
        gca_axioms = len(list(self.ontology.general_class_axioms()))

        return {
            "n_classes": len(classes),
            "n_object_properties": len(object_properties),
            "n_data_properties": len(data_properties),
            "n_named_individuals": len(named_individuals),
            "n_non_superfluous_classes": len(non_superfluous_classes),
            "n_non_superfluous_object_properties": len(non_superfluous_object_properties),
            "n_non_superfluous_data_properties": len(non_superfluous_data_properties),
            "n_non_superfluous_named_individuals": len(non_superfluous_named_individuals),
            "n_t_box_axioms": t_box_axioms_count,
            "n_a_box_axioms": a_box_axioms_count,
            "n_r_box_axioms": r_box_axioms_count,
            "n_gca_axioms": gca_axioms,
            "class_taxonomic_depth": self._compute_class_taxonomic_depth(),
            "object_property_taxonomic_depth": self._compute_op_taxonomic_depth(),
            "axiomatically_well_defined_classes": len(class_is_axiomatically_well_defined),
        }

    def contains_axiom(
        self,
        axiom: OWLAxiom,
        ignore_annotations: bool = False,
        include_imports_closure: bool = False,
    ) -> bool:
        """Check if the ontology contains a specific axiom.

        Args:
            axiom: An OWL axiom (e.g., OWLSubClassOfAxiom, OWLObjectPropertyAssertionAxiom, etc.) to be checked in the ontology.
            ignore_annotations: If True, the axiom matches regardless of its annotations. Defaults to False.
            include_imports_closure: If True, also search the ontologies in the imports closure. Defaults to False.

        Returns:
            True if the ontology contains the axiom, False otherwise.
        """
        self._check_ontology_initialized()
        # return self.ontology.contains_axiom(axiom)
        return contains_axiom(
            self.ontology,
            axiom,
            ignore_annotations=ignore_annotations,
            include_imports_closure=include_imports_closure,
        )

    def get_punned_iris(self) -> set[IRI]:
        """Get all punned IRIs in the ontology. Punned IRIs are IRIs that are used for multiple types of entities (e.g., a class and an individual with the same IRI)."""
        # use the getPunnedIRIs method from the OWLOntology class to get all punned IRIs in the ontology
        self._check_ontology_initialized()
        hashset = self.ontology.owlapi_ontology.getPunnedIRIs(self.ontology._get_imports_enum(True))
        punned_iris = set()
        for j_iri in hashset:
            punned_iris.add(self.ontology.mapper.map_(j_iri))
        return punned_iris

    def make_tools(self):
        """Make tools for the ontology manager. This is a placeholder for future functionality."""
        self._check_ontology_initialized()
        # Return all the ontology management methods
        return {
            "declare_prefix": self.declare_prefix,
            "declare_class": self.declare_class,
            "declare_object_property": self.declare_object_property,
            "declare_datatype_property": self.declare_datatype_property,
            "declare_named_individual": self.declare_named_individual,
            "delete_entity": self.delete_entity,
            "add_axiom": self.add_axiom,
            "delete_axiom": self.delete_axiom,
            "replace_axiom": self.replace_axiom,
            "save_ontology": self.save_ontology,
            "view": self.view,
            "check_consistency": self.check_consistency,
            "check_unsatisfiable_classes": self.check_unsatisfiable_classes,
            "classes": self.classes,
            "object_properties": self.object_properties,
            "data_properties": self.data_properties,
            "named_individuals": self.named_individuals,
            "statistics": self.statistics,
        }

    def import_static(self, ontology_managers: list["OntologyManager"]) -> None:
        """Import a snapshot of the ontologies from other OntologyManager instances into this ontology manager.

        This is useful for combining multiple ontologies into a single ontology.

        Args:
            ontology_managers (List[OntologyManager]): A list of OntologyManager instances whose ontologies will be imported into this ontology manager.
        """
        self._check_ontology_initialized()
        # Check that no two ontology managers have the same name
        names = [om.name for om in ontology_managers]
        names += [self.name]
        duplicates = set([name for name in names if names.count(name) > 1])
        if len(duplicates) > 0:
            raise ValueError(
                f"Cannot import ontologies from ontology managers with duplicate names: {duplicates}. Each ontology manager must have a unique name."
            )

        # Check that an import is possible without punning?

        punning_graph = _make_punning_graph(ontology_managers + [self])
        punning_report = _make_punning_report(punning_graph)
        # Condition for import to be allowed: no punned IRIs in the combined ontology managers
        if len(punning_report) > 0 and not self.allow_iri_punning:
            # Return the punning report as a string
            report_str = json.dumps(punning_report, indent=4)
            raise ValueError(
                "Import canceled. Importing the ontologies would result in punned IRIs, which is not allowed. "
                f"Punned IRIs found (IRI as keys, mappings from entity type to list of ontology manager names as values):\n{report_str}"
            )

        for om in ontology_managers:
            if not isinstance(om, OntologyManager):
                raise TypeError(
                    f"Expected ontology manager to be an instance of OntologyManager, got {type(om).__name__} instead ({om!r})."
                )
            import_ontology_owlapy(self.ontology, om.ontology)
            # Move the prefixes too
            for prefix, iri in om.prefixes.items():
                self.declare_prefix(prefix, iri)
                self.imports[om.name] = om

    def annotation_assertion_axioms(
        self, entity: OWLEntity, include_imports: bool = False
    ) -> list[OWLAnnotationAssertionAxiom]:
        """Get all annotation assertion axioms for a given entity in the ontology.

        Args:
            entity: An OWLEntity (e.g., OWLClass, OWLObjectProperty, OWLDataProperty, OWLNamedIndividual) for which to retrieve annotation assertion axioms.
            include_imports: Whether to include annotation assertion axioms from imported ontologies. Defaults to False.

        Returns:
            A list of OWLAnnotationAssertionAxiom objects associated with the given entity.
        """
        self._check_ontology_initialized()
        if not isinstance(entity, OWLEntity):
            raise TypeError(
                f"Expected entity to be an instance of OWLEntity (OWLClass, OWLObjectProperty, OWLDataProperty, OWLNamedIndividual), got {type(entity).__name__} instead ({entity!r})."
            )
        if not include_imports:
            return list(self.ontology.annotation_assertion_axioms(entity, include_imports))
        mapper = self.ontology.mapper
        owlapi_ontology = self.ontology.owlapi_ontology
        j_imports_enum = self.ontology._get_imports_enum(True)
        j_entity = mapper.map_(entity)
        j_iri = j_entity.getIRI()
        j_axioms = owlapi_ontology.getAnnotationAssertionAxioms(j_iri, j_imports_enum)
        axioms = [mapper.map_(j_axiom) for j_axiom in j_axioms]
        return axioms

    ### Checks against real queries ###
    def execute_sparql_query(
        self, query: str, ontology_entities_in_query: list[OWLEntity] | None = None
    ):
        # TODO: Do something with the query.
        # For now, under the hood, we just check that all the entities in the query are present in the ontology, including imports.
        if ontology_entities_in_query is not None:
            if not isinstance(ontology_entities_in_query, list):
                raise TypeError(
                    f"Expected ontology_entities_in_query to be a list of OWLEntity instances, got {type(ontology_entities_in_query).__name__} instead ({ontology_entities_in_query!r})."
                )
            if len(ontology_entities_in_query) == 0:
                raise ValueError(
                    "The list of ontology entities in the SPARQL query is empty. Please provide a non-empty list of OWLEntity instances."
                )
            for entity in ontology_entities_in_query:
                # If entity is in reserved vocabulary, skip the check
                if entity in {
                    OWLThing,
                    OWLNothing,
                    OWLTopObjectProperty,
                    OWLBottomObjectProperty,
                    OWLTopDataProperty,
                    OWLBottomDataProperty,
                }:
                    continue
                if isinstance(
                    entity,
                    (OWLClass, OWLObjectProperty, OWLDataProperty, OWLNamedIndividual),
                ) and not _is_in_signature(entity, self.ontology, include_imports_closure=True):
                    raise ValueError(
                        f"The entity {entity} is used in the SPARQL query, but is not present in the ontology ({self.name}), imports included."
                    )
            logger.info(
                f"Successfully verified that all entities in the SPARQL query are present in the ontology ({self.name}), imports included."
            )
        # print(f"Server is currently unavailable. Check manually if the query is valid.")

    def _check_if_in_signature(self, owl_entities: list[OWLEntity]) -> None:
        """Check if the given OWL entities are present in the ontology's signature, including imports.

        Args:
            owl_entities (List[OWLEntity]): A list of OWLEntity instances to check.

        Raises:
            ValueError: If any of the entities are not present in the ontology's signature, including imports.
        """
        self._check_ontology_initialized()
        for entity in owl_entities:
            # If entity is in reserved vocabulary, skip the check
            if entity in {
                OWLThing,
                OWLNothing,
                OWLTopObjectProperty,
                OWLBottomObjectProperty,
                OWLTopDataProperty,
                OWLBottomDataProperty,
            }:
                continue
            if isinstance(
                entity,
                (OWLClass, OWLObjectProperty, OWLDataProperty, OWLNamedIndividual),
            ) and not _is_in_signature(entity, self.ontology, include_imports_closure=True):
                raise ValueError(
                    f"The entity {entity} is used in the query, but is not present in the ontology ({self.name}), imports included."
                )
        logger.info(
            f"Successfully verified that all entities are present in the ontology ({self.name}), imports included."
        )

    def execute_class_expression_query(self, query: OWLClassExpression):
        if not isinstance(query, OWLClassExpression):
            raise TypeError(
                f"Expected query to be an instance of OWLClassExpression, got {type(query).__name__} instead ({query!r})."
            )
        # Verify that everything in the CE's signature is in the ontology?
        # Currently no pythonic method to obtain signature, we go through java again
        mapper = self.ontology.mapper
        owlapi_ontology = self.ontology.owlapi_ontology
        j_imports_enum = self.ontology._get_imports_enum(True)
        j_ce = mapper.map_(query)
        j_signature = j_ce.getSignature()
        entities_in_signature = [mapper.map_(j_entity) for j_entity in j_signature]
        for j_entity in j_signature:
            entity = mapper.map_(j_entity)
            entities_in_signature.append(entity)
        # TODO: Because there is currently no clean way of getting entities with import closure
        # (it doesn't work right now, will probably be fixed later)
        # we have to get all signature elements ourselves.
        self._check_if_in_signature(list(set(entities_in_signature)))
        reasoner = SyncReasoner(self.ontology, reasoner=self.reasoner_name)
        # Get subclasses and individuals
        subclasses = list(reasoner.sub_classes(query, direct=False))
        individuals = list(reasoner.instances(query, direct=False))
        reasoner.close()
        logger.info(
            "Class expression query executed successfully. "
            f"Found {len(subclasses)} subclasses and {len(individuals)} individuals for the class expression {query}."
            f"Subclasses: {subclasses}\n"
            f"Individuals: {individuals}"
        )
        return subclasses, individuals

    def check_entailment(self, axiom: OWLAxiom, timeout: int = 100) -> bool:
        """Check whether a given axiom is entailed by the ontology using a reasoner.

        Args:
            axiom (OWLAxiom): The OWL axiom to check for entailment.
            timeout (int): Maximum time in seconds for the reasoner. Defaults to 100.

        Returns:
            bool: True if the axiom is entailed by the ontology, False otherwise.
        """
        self._check_ontology_initialized()
        axiom_signature = axiom.signature()
        self._check_if_in_signature(list(axiom_signature))
        reasoner = SyncReasoner(self.ontology, reasoner=self.reasoner_name)
        is_entailed = reasoner.is_entailed(axiom, timeout=timeout)
        reasoner.close()
        logger.info(
            f"The axiom {axiom} is {'entailed' if is_entailed else 'not entailed'} by the ontology ({self.name})."
        )
        return is_entailed

    def _annotation_asertion_axioms(
        self, entity: OWLEntity, include_imports_closure: bool = True
    ) -> Iterable[OWLAnnotationAssertionAxiom]:
        """Gets the annotation assertion axioms about the given entity in this ontology.

        For example its `rdfs:label`/`rdfs:comment` or any other `owl:AnnotationProperty` assertion.

        Args:
            entity: The entity (or its IRI directly) to get annotation assertions for.
            include_imports_closure: Whether to include the imports closure when retrieving annotation assertions.

        Returns:
            Annotation assertion axioms whose subject is the given entity's IRI.
        """
        subject_iri = entity if isinstance(entity, IRI) else entity.iri
        return self.ontology.mapper.map_(
            self.ontology.owlapi_ontology.getAnnotationAssertionAxioms(
                self.ontology.mapper.map_(subject_iri),
                self.ontology._get_imports_enum(include_imports_closure),
            )
        )

    def get_entity_info(self, entity: OWLEntity | IRI) -> dict[str, Any]:
        """Get information about an entity in the ontology."""
        logger.info(f"Getting information about entity: {entity}")
        # Check if the entity is in the ontology's signature, including imports
        if isinstance(entity, OWLEntity):
            if not _is_in_signature(entity, self.ontology, include_imports_closure=True):
                raise ValueError(
                    f"The entity {entity} is not present in the ontology ({self.name}), imports included."
                )
        annotations = self._annotation_asertion_axioms(entity=entity, include_imports_closure=True)
        labels = []
        comments = []
        for annotation in annotations:
            logger.info(f"Processing annotation: {annotation}")
            if (
                annotation.get_property().iri.as_str()
                == "http://www.w3.org/2000/01/rdf-schema#label"
            ):
                labels.append(annotation.get_value().as_literal().get_literal())
            elif (
                annotation.get_property().iri.as_str()
                == "http://www.w3.org/2000/01/rdf-schema#comment"
            ):
                comments.append(annotation.get_value().as_literal().get_literal())

        return {
            "entity": (entity.iri.as_str() if isinstance(entity, OWLEntity) else entity.as_str()),
            "labels": labels,
            "comments": comments,
        }


def _make_punning_graph(ontology_managers: list[OntologyManager]) -> nx.Graph:
    """Make a graph of punned IRIs from a list of ontology managers.

    Each node in the graph represents an IRI, or a manager, and a labeled edge between an IRI and a manager indicates that the IRI is used in that manager.
    Edge labels indicate the type of entity (class, object property, data property, or individual) that the IRI is used for in that manager.

    Args:
        ontology_managers (List[OntologyManager]): A list of OntologyManager instances to analyze for punned IRIs.

    Returns:
        nx.Graph: A NetworkX graph representing the punned IRIs and their usage across the ontology managers.
    """
    graph = nx.MultiDiGraph()
    # Add ontology managers as nodes
    for om in ontology_managers:
        if not isinstance(om, OntologyManager):
            raise TypeError(
                f"Expected ontology manager to be an instance of OntologyManager, got {type(om).__name__} instead ({om!r})."
            )
        graph.add_node(om.name, type="ontology_manager", namespace=om.default_namespace)

    for om in ontology_managers:
        if not isinstance(om, OntologyManager):
            raise TypeError(
                f"Expected ontology manager to be an instance of OntologyManager, got {type(om).__name__} instead ({om!r})."
            )
        for entity in om.classes():
            graph.add_node(entity.iri.as_str(), type="iri")
            graph.add_edge(
                entity.iri.as_str(),
                om.name,
                type="class",
            )
        for entity in om.object_properties():
            graph.add_node(entity.iri.as_str(), type="iri")
            graph.add_edge(
                entity.iri.as_str(),
                om.name,
                type="object_property",
            )
        for entity in om.data_properties():
            graph.add_node(entity.iri.as_str(), type="iri")
            graph.add_edge(
                entity.iri.as_str(),
                om.name,
                type="data_property",
            )
        for entity in om.named_individuals():
            graph.add_node(entity.iri.as_str(), type="iri")
            graph.add_edge(
                entity.iri.as_str(),
                om.name,
                type="named_individual",
            )
    return graph


def _make_punning_report(
    punning_graph: nx.MultiDiGraph,
) -> dict[str, dict[str, list[str]]]:
    """Make a report of punned IRIs from a punning graph.

    The report is a dictionary where each key is a punned IRI, and the value is another dictionary with keys "classes", "object_properties", "data_properties", and "named_individuals", each containing a list of ontology manager names where the IRI is used for that type of entity.

    Args:
        punning_graph (nx.MultiDiGraph): A NetworkX graph representing the punned IRIs and their usage across the ontology managers.

    Returns:
        Dict[str, Dict[str, List[str]]]: A report of punned IRIs and their usage across the ontology managers.
    """
    report = {}
    # For every entity, check which entity has more than one outgoing edge type (class, object property, data property, named individual)
    for node in punning_graph.nodes():
        if punning_graph.nodes[node]["type"] == "iri":
            edge_types = set()
            for _, _, edge_data in punning_graph.out_edges(node, data=True):
                edge_types.add(edge_data["type"])
            if len(edge_types) > 1:
                # This IRI is punned
                report[node] = {
                    "classes": [],
                    "object_properties": [],
                    "data_properties": [],
                    "named_individuals": [],
                }
                for _, om_name, edge_data in punning_graph.out_edges(node, data=True):
                    if edge_data["type"] == "class":
                        report[node]["classes"].append(om_name)
                    elif edge_data["type"] == "object_property":
                        report[node]["object_properties"].append(om_name)
                    elif edge_data["type"] == "data_property":
                        report[node]["data_properties"].append(om_name)
                    elif edge_data["type"] == "named_individual":
                        report[node]["named_individuals"].append(om_name)
    return report


def check_disjointness(ontology_manager: OntologyManager) -> None:
    """Check that the ontology contains some disjointness axioms. If no disjointness axioms are found, a ValueError will be raised with a detailed justification."""
    # Ontology must contain some disjointness axioms
    contains_disjointness_axioms = False
    for ax in ontology_manager.ontology.get_tbox_axioms():
        if isinstance(
            ax,
            (OWLDisjointClassesAxiom,),
        ):
            contains_disjointness_axioms = True
            break
    if not contains_disjointness_axioms:
        raise ValueError(
            "Ontology is required to contain some disjointness axioms. Please add disjointness axioms to the ontology before resubmitting."
        )


def verify_domain_range(
    ontology_manager: OntologyManager,
    renderer: FunctionalOWLSyntaxOWLObjectRenderer | None = None,
) -> dict[str, dict[str, set[OWLClass]]]:
    """Verify that each object property in the ontology has at most one domain and one range axiom. If any object property has multiple domain or range axioms, a ValueError will be raised with a detailed justification."""
    ops = ontology_manager.object_properties(include_imports=True)
    op_dr = {op.iri.as_str(): {"domain": set(), "range": set()} for op in ops}
    for op in ops:
        for ax in ontology_manager.ontology.object_property_domain_axioms(op):
            domain = ax.get_domain()
            if isinstance(domain, OWLClass):
                op_dr[op.iri.as_str()]["domain"].add(domain)
        for ax in ontology_manager.ontology.object_property_range_axioms(op):
            range_ = ax.get_range()
            if isinstance(range_, OWLClass):
                op_dr[op.iri.as_str()]["range"].add(range_)
    unique_domain_range_violations = dict()
    for op_iri, dr in op_dr.items():
        if len(dr["domain"]) > 1 or len(dr["range"]) > 1:
            unique_domain_range_violations[op_iri] = dr
    if unique_domain_range_violations:
        violation_str = "The ontology contains object properties with multiple domain or range axioms, which may lead to inconsistencies.\n"
        for op_iri, dr in unique_domain_range_violations.items():
            violation_str += f"- Object Property: {op_iri}\n"
            if len(dr["domain"]) > 1:
                violation_str += f"  Domains: {', '.join([str(d) for d in dr['domain']])}\n"
            if len(dr["range"]) > 1:
                violation_str += f"  Ranges: {', '.join([str(r) for r in dr['range']])}\n"
        violation_str += "Please review the ontology and ensure that each object property has at most one domain and one range axiom before resubmitting."
        raise ValueError(violation_str)

    return op_dr


def check_labels_and_comments(
    ontology_manager: OntologyManager,
    renderer: FunctionalOWLSyntaxOWLObjectRenderer | None = None,
) -> None:
    """Check that all classes, object properties, data properties, and named individuals in the ontology have rdfs:label and rdfs:comment annotations. If any entity is missing a label or comment, a ValueError will be raised with a detailed justification."""
    missing_labels = []
    missing_comments = []
    all_entities = set(ontology_manager.ontology.get_signature(include_imports_closure=True))
    for entity in all_entities:
        if not isinstance(
            entity,
            (OWLClass, OWLObjectProperty, OWLDataProperty, OWLNamedIndividual),
        ):
            continue  # Skip non-entity types
        if entity in {
            OWLThing,
            OWLNothing,
            OWLTopObjectProperty,
            OWLBottomObjectProperty,
            OWLTopDataProperty,
            OWLBottomDataProperty,
        }:
            continue  # Skip reserved entities
        found_label = False
        found_comment = False
        for ax in ontology_manager.annotation_assertion_axioms(entity, include_imports=True):
            if ax.get_property() == rdfs_label:
                found_label = True
            elif ax.get_property() == rdfs_comment:
                found_comment = True
        if not found_label:
            missing_labels.append(entity)
        if not found_comment:
            missing_comments.append(entity)

    if missing_labels or missing_comments:
        error_message = "The ontology contains entities that are missing rdfs:label or rdfs:comment annotations.\n"
        if missing_labels:
            error_message += "Entities missing rdfs:label:\n"
            for entity in missing_labels:
                error_message += f"- {renderer.render(entity) if renderer else entity}\n"
        if missing_comments:
            error_message += "Entities missing rdfs:comment:\n"
            for entity in missing_comments:
                error_message += f"- {renderer.render(entity) if renderer else entity}\n"
        error_message += "Please add the missing annotations to the entities before resubmitting."
        raise ValueError(error_message)


def check_output(
    ontology_manager: OntologyManager,
    require_annotations: bool = False,
    require_disjointness: bool = False,
    timeout=300,
) -> bool:
    """Function to check the output of the ontology manager for consistency and satisfiability of classes. If the ontology is inconsistent or contains unsatisfiable classes, a ValueError will be raised with a detailed justification.

    Args:
        ontology_manager (OntologyManager): An instance of the OntologyManager class to be checked.
        require_annotations (bool): If True, all entities in the ontology must have rdfs:label and rdfs:comment annotations. Defaults to False.
        require_disjointness (bool): If True, the ontology must contain some disjointness axioms. Defaults to False.
        timeout (int): Maximum time in seconds for the consistency check. Defaults to 300.

    Returns:
        bool: True if the ontology was successfully submitted, False otherwise.

    Raises:
        ValueError: If the ontology is inconsistent or contains unsatisfiable classes, with detailed justification provided in the error message.
    """
    time_start = time.time()
    if require_disjointness:
        check_disjointness(ontology_manager)

    consistency_check_result, reasoner = ontology_manager.check_consistency(
        close_reasoner=False, timeout=timeout
    )
    has_imports = len(list(ontology_manager.imports)) > 0

    namespace_list = []
    for prefix, namespace in ontology_manager.prefixes.items():
        try:
            namespace_list.append(namespaces.Namespaces(prefix=prefix, ns=namespace))
        except Exception as e:
            print(f"Failed to add namespace: prefix={prefix}, namespace={namespace}, error={e}")

    sfp = SimpleShortFormFunctionalProvider(other_namespaces=namespace_list)

    renderer_with_prefix = FunctionalOWLSyntaxOWLObjectRenderer(short_form_provider=sfp)
    # Check for punning
    if not ontology_manager.allow_iri_punning:
        punning_graph = _make_punning_graph([ontology_manager])
        punning_report = _make_punning_report(punning_graph)
        if len(punning_report) > 0:
            report_str = json.dumps(punning_report, indent=4)
            reasoner.close()
            raise ValueError(
                "Ontology is not allowed to have punned IRIs, but punned IRIs were found. "
                f"Punned IRIs found (IRI as keys, mappings from entity type to list of ontology manager names as values):\n{report_str}"
            )

    if not consistency_check_result:
        # Justify inconsistency
        justifications = reasoner.create_inconsistency_justifications(1)
        reasoner.close()
        if not justifications:
            raise ValueError(
                "Ontology is inconsistent, but no justifications found. Please review the ontology and repair the inconsistencies before resubmitting."
            )
        justification = justifications[0]  # Set of OWLAxiom
        justification_str = "The ontology is inconsistent due to the following axioms:\n"
        for axiom in justification:
            # Try to find provenance
            if has_imports:
                provenance_list = track_provenance(axiom, ontology_manager)
                if provenance_list:
                    provenance_str = f" (Provenance: {', '.join(provenance_list)})"
                else:
                    provenance_str = f"(from {ontology_manager.name})"
            else:
                provenance_str = ""
            justification_str += "- " + renderer_with_prefix.render(axiom) + provenance_str + "\n"
        justification_str += "Please review the ontology and repair the inconsistencies (e.g., remove or modify conflicting axioms) before resubmitting."
        raise ValueError(justification_str)
    # satisfiability_check_results = list(ontology_manager.check_unsatisfiable_classes())
    # To be more efficient, we re-use the reasoner that already checked for consistency
    satisfiability_check_results = set(reasoner.unsatisfiable_classes(timeout=timeout))
    if OWLNothing in satisfiability_check_results:
        satisfiability_check_results.remove(OWLNothing)
    satisfiability_check_results = list(satisfiability_check_results)

    if len(satisfiability_check_results) > 0:
        unsatisfiable_classes_str = "The ontology contains the following unsatisfiable classes.\n"
        for cls in satisfiability_check_results:
            unsatisfiable_classes_str += "- " + renderer_with_prefix.render(cls) + "\n"
            # Find justification
            unsatisfiable_justifications = reasoner.create_axiom_justifications(
                OWLSubClassOfAxiom(cls, OWLNothing), 1
            )
            if unsatisfiable_justifications:
                justification = unsatisfiable_justifications[0]
                unsatisfiable_classes_str += "  Justification:\n"
                for axiom in justification:
                    if has_imports:
                        provenance_list = track_provenance(axiom, ontology_manager)
                        if provenance_list:
                            provenance_str = f" (Provenance: {', '.join(provenance_list)})"
                        else:
                            provenance_str = f"(from {ontology_manager.name})"
                    else:
                        provenance_str = f"(from {ontology_manager.name})"
                    unsatisfiable_classes_str += (
                        "  - " + renderer_with_prefix.render(axiom) + provenance_str + "\n"
                    )
        reasoner.close()
        unsatisfiable_classes_str += "Please review the ontology and repair the unsatisfiable classes (e.g., remove or modify conflicting axioms) before resubmitting."
        raise ValueError(unsatisfiable_classes_str)

    # output_ontology = ontology_manager.view()

    # Verify domain-range axioms
    op_dr = verify_domain_range(ontology_manager)
    if require_annotations:
        check_labels_and_comments(ontology_manager, renderer=renderer_with_prefix)

    time_end = time.time()
    logger.info(
        f"Ontology output check completed successfully in {time_end - time_start:.2f} seconds."
    )
    if timeout and time_end - time_start > timeout:
        logger.warning(
            f"Ontology output check took {time_end - time_start:.2f} seconds, which exceeds the specified timeout of {timeout} seconds. "
            "Consider simplifying the ontology, e.g., by removing unnecessary complex axioms not needed for the task."
        )

    return True


def track_provenance(
    axiom: OWLAxiom, ontology_manager: OntologyManager, include_self: bool = True
) -> list[str]:
    """Track the provenance of an axiom in the ontology manager. Returns a list of ontology manager names where the axiom is found.

    Args:
        axiom: An OWL axiom (e.g., OWLSubClassOfAxiom, OWLObjectPropertyAssertionAxiom, etc.) to track in the ontology manager.
        ontology_manager: An instance of the OntologyManager class to be checked.
        include_self: If True, also check the given ontology manager itself, not only its imports. Defaults to True.

    Returns:
        A list of ontology manager names where the axiom is found.
    """
    if not isinstance(ontology_manager, OntologyManager):
        raise TypeError(
            f"Expected ontology manager to be an instance of OntologyManager, got {type(ontology_manager).__name__} instead ({ontology_manager!r})."
        )
    provenance_list = []
    for om_name, om in ontology_manager.imports.items():
        if om.contains_axiom(axiom):
            provenance_list.append(om_name)
    if include_self and ontology_manager.contains_axiom(axiom):
        provenance_list.append(ontology_manager.name)
    return provenance_list
