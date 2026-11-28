"""Preflight del instalador adaptado, sin Spark, SDK ni accesos externos."""
import ast
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock

BASE = Path(__file__).resolve().parents[2] / "notebooks"
NOTEBOOK = json.loads((BASE / "00_instalar_modelo_hotelero.ipynb").read_text(encoding="utf-8"))

def text(cell):
    return "".join(cell["source"]) if isinstance(cell["source"], list) else cell["source"]

class InstallerGuardTests(unittest.TestCase):
    def namespace(self, existing=()):
        source = next(text(c) for c in NOTEBOOK["cells"] if c["cell_type"] == "code" and "def comprobar_destino_y_plan" in text(c))
        tree = ast.parse(source)
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef))
        cfg = {
            "operation":"install","industry":"travel_hospitality","model_size":"mvm",
            "catalog":"mallorca_hospitality","cataloging_style":"One Catalog","local_install":"",
            "source_ref":"86ec898750bde396548c19b798237899a7b8cfd6",
            "source_repo":"databricks-industry-solutions/lakehouse-industry-data-models",
            "include_metrics":False,"sample":{"enabled":True,"rows":10,"llm":False},
        }
        spark=Mock()
        spark.sql.return_value.take.return_value=list(existing)
        def plan(value):
            value["resolved_version"]="v2"
            value["target_catalogs"]=["mallorca_hospitality"]
            return {"tables":["CREATE TABLE mallorca_hospitality.property.property (id BIGINT)"]}
        env={"resolve_config":lambda:cfg, "spark":spark,"build_plan":Mock(side_effect=plan),"print":Mock()}
        exec(compile(ast.Module(body=[function],type_ignores=[]),"<preflight>","exec"),env)
        return env, cfg

    def test_existing_domain_objects_block_before_plan(self):
        env,_=self.namespace(existing=[("property","property")])
        with self.assertRaisesRegex(RuntimeError,"Ya existen objetos"):
            env["comprobar_destino_y_plan"]()
        env["build_plan"].assert_not_called()
        sql=env["spark"].sql.call_args.args[0]
        self.assertTrue(sql.lstrip().startswith("SELECT"))

    def test_empty_catalog_allows_read_only_plan(self):
        env,_=self.namespace()
        env["comprobar_destino_y_plan"]()
        env["build_plan"].assert_called_once()

    def test_changed_destination_or_llm_is_rejected(self):
        for field,value in (("catalog","other"),("operation","uninstall"),("source_ref","main"),("include_metrics",True)):
            with self.subTest(field=field):
                env,cfg=self.namespace()
                cfg[field]=value
                with self.assertRaises(AssertionError): env["comprobar_destino_y_plan"]()
                env["spark"].sql.assert_not_called()

    def test_final_cell_rechecks_immediately_before_main(self):
        calls=[node.value.func.id for node in ast.parse(text(NOTEBOOK["cells"][-1])).body if isinstance(node,ast.Expr)]
        self.assertEqual(calls,["comprobar_destino_y_plan","main"])

    def test_all_four_notebooks_are_valid_unexecuted_artifacts(self):
        import nbformat
        for name in ("00_instalar_modelo_hotelero.ipynb","01_cargar_datos_demo.ipynb",
                     "02_publicar_vistas_demo.ipynb","03_observar_uso_y_costes.ipynb"):
            with self.subTest(name=name):
                nb=nbformat.read(BASE/name,as_version=4)
                nbformat.validate(nb)
                for cell in nb.cells:
                    if cell.cell_type=="code":
                        ast.parse(cell.source)
                        self.assertIsNone(cell.execution_count)
                        self.assertFalse(cell.outputs)

if __name__=="__main__":
    unittest.main()
