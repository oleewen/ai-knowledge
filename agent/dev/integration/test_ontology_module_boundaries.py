"""Regression tests for the extracted ontology APIs."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from rdflib import Graph, Literal, Namespace
from rdflib.namespace import RDF, RDFS, SH

from modules.knowledge.ontology.engine.inference import run_owlrl
from modules.knowledge.ontology.engine.validation import run_shacl
from modules.knowledge.ontology.model.status import ValidationStatus
from modules.knowledge.ontology.model.terms import GraphIRI, Quad, Source, Term, TermKind
from modules.knowledge.ontology.query.api import load_dataset
from modules.knowledge.ontology.storage.atomic import atomic_replace_db
from modules.knowledge.ontology.storage.sqlite_store import StrictStore


EX = Namespace("https://example.test/ontology#")


class OntologyModules(unittest.TestCase):
    def test_extension_through_inference_storage_and_query(self):
        ontology, asserted, shapes = Graph(), Graph(), Graph()
        ontology.add((EX.extension, RDFS.subPropertyOf, EX.label))
        statement = (EX.entity, EX.extension, Literal("value"))
        asserted.add(statement)
        entity_type = (EX.entity, RDF.type, EX.Entity)
        asserted.add(entity_type)
        shapes.add((EX.shape, RDF.type, SH.NodeShape))
        shapes.add((EX.shape, SH.targetClass, EX.Entity))
        shapes.add((EX.shape, SH.property, EX.property_shape))
        shapes.add((EX.property_shape, SH.path, EX.extension))
        shapes.add((EX.property_shape, SH.minCount, Literal(1)))
        self.assertEqual(run_shacl(ontology, asserted, shapes).status, ValidationStatus.PASS)
        asserted.remove(statement)
        self.assertEqual(run_shacl(ontology, asserted, shapes).status, ValidationStatus.FAIL)
        asserted.add(statement)
        source = Source("document", "docs/entity.md", "Entity", 1, 1, *("0" * 64,) * 3)
        inference = run_owlrl(ontology, asserted, source_map={statement: (source,), entity_type: (source,)})
        self.assertEqual(inference.status, ValidationStatus.PASS)
        record = next(record for record in inference.provenance
                      if record.triple == (EX.entity, EX.label, Literal("value")))
        self.assertEqual(record.sources, (source,))
        with TemporaryDirectory() as directory:
            path = Path(directory) / "index.sqlite3"
            store = StrictStore(path)
            try:
                store.initialize()
                store.add_source(source)
                for predicate, graph, origin in [(EX.extension, GraphIRI.ASSERTED, "asserted"),
                                                 (EX.label, GraphIRI.INFERRED, "inferred")]:
                    store.add_quad(Quad(graph, Term(TermKind.IRI, str(EX.entity)),
                                        Term(TermKind.IRI, str(predicate)),
                                        Term(TermKind.LITERAL, "value"), (source,), origin))
            finally:
                store.close()
            dataset = load_dataset({"db_path": path})
            self.assertIn(statement, dataset.graph(GraphIRI.ASSERTED.value))
            self.assertIn(record.triple, dataset.graph(GraphIRI.INFERRED.value))
            before = path.read_bytes()
            staging = path.with_name("staged.sqlite3")
            staging.write_bytes(before)
            with patch("modules.knowledge.ontology.storage.atomic._fsync_directory",
                       side_effect=OSError("injected failure")):
                with self.assertRaises(OSError):
                    atomic_replace_db(staging, path)
            self.assertEqual(path.read_bytes(), before)
