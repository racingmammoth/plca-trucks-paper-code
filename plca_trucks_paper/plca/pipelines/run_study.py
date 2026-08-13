# plca/pipelines/run_study.py
import json
from pathlib import Path
import re
import unicodedata
from datetime import datetime

from typing import Any, Dict

import bw2data as bd

from plca.config.loader import load_all
from plca.domain.spec_compiler import compile_base_specs, compile_full_specs
from plca.gateways.brightway import run_nodes_all_methods_multilca, write_foreground

from plca.domain.my_dataclasses import BaseCaseGraph, FullCaseGraph, Node


from plca.pipelines.results_store import (
    append_jsonl,
    finalize_parquet,
    iter_result_rows,
    write_cases_index,
)

import time


def slugify_filename(region: str) -> str:
    # Normalize unicode (just defensive)
    region = unicodedata.normalize("NFKC", region)

    # Replace path-dangerous characters with underscores
    #  / \ : * ? " < > |   (Windows)  + whitespace → "_"
    region = re.sub(r'[\/\\\:\*\?\"\<\>\|]', '_', region)

    # Replace spaces with underscores
    region = re.sub(r"\s+", "_", region)

    # Collapse multiple underscores
    region = re.sub(r"_+", "_", region)

    # Strip leading/trailing underscores
    region = region.strip("_")

    return region


# TODO it is time to refactor this function, it is getting too big!
def run_plca(project_name: str,
             config_dir: Path,
             outdir: Path,
             db_names: Dict[int, Dict[str, Any]],
             study_location: Path
             ) -> str:
    print(f"Running pLCA ({study_location})...") # TODO maybe output how many scenarios (but would be annoying to fetch already here)
    bd.projects.set_current(project_name)
    
    study_spec, databases, scenarios_cfg, loaded_cases = load_all(config_dir, db_names, study_location)
    params = study_spec.params

    now = datetime.now()
    cur_datetime = now.strftime("%Y-%m-%d_%H_%M_%S")
    out = outdir / cur_datetime
    out.mkdir(parents=True, exist_ok=True)

    (out / "study.json").write_text(
        json.dumps(
            {
                "study": study_spec.model_dump(),
                "scenarios_cfg": scenarios_cfg,
                "created_at": cur_datetime,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    out_cases = out / "cases"
    out_cases.mkdir(parents=True, exist_ok=True)

    # aggregated output files for the whole run
    agg_jsonl = out / "results_long.jsonl"
    if agg_jsonl.exists():
        agg_jsonl.unlink()

    cases_index: dict[str, dict[str, object]] = {}

    start_time = time.time()
    writing_time = 0.0
    running_time = 0.0

    for year in study_spec.years:
        base_cases = loaded_cases[year].base_cases
        full_cases = loaded_cases[year].full_cases
        total_number_full_cases = len(full_cases)
        print(f"  - Working on {total_number_full_cases} cases for year {year}.")
   
        base_graphs: dict[str, BaseCaseGraph] = {}
        full_graphs: list[FullCaseGraph] = []

        all_nodes: list[Node] = []

        for base_case in base_cases.values():
            base_specs = compile_base_specs(base_case)

            base_graphs[base_case.base_id] = base_specs
            all_nodes.extend(base_specs.nodes)
        
        for full_case in full_cases.values():
            base_spec_id = full_case.base_id
            full_specs = compile_full_specs(base_graphs[base_spec_id],
                                            full_case,
                                            base_cases[base_spec_id].truck,
                                            params.parameters,
                                            production_year=year,
                                            databases=databases,
                                            temporal_mode=study_spec.temporal_mode
                                            )
            
            full_graphs.append(full_specs)
            all_nodes.extend(full_specs.nodes)

        start_writing_time = time.time()
        cur_fg_db_name = write_foreground(all_nodes,
                                          databases[year]["product_db_name"],
                                          databases[year]["component_db_name"])
        writing_time += time.time() - start_writing_time

        all_node_codes = sorted({node.code for node in all_nodes})
        node_codes_to_name_role: dict[str, dict[str, str]] = {
            node.code : {"name": node.name, "role": node.role} for node in all_nodes
            }

        start_running_time = time.time()
        all_results = run_nodes_all_methods_multilca(cur_fg_db_name, all_node_codes, study_spec.lcia_methods)
        running_time += time.time() - start_running_time

        # TODO avoid this semi-duplication!
        for base_graph in base_graphs.values():
            node_codes = [n.code for n in base_graph.nodes]

            # TODO maybe make this 3D?
            results_for_graph = {m: {c: all_results[m][c] for c in node_codes} for m in all_results}

            base_spec = base_cases[base_graph.base_spec_id]
            filename = slugify_filename(
                f"results_{base_spec.truck.id}_{base_spec.scenario}_{year}.json"
            )
            case_path = out_cases / f"case_{filename}"

            case_payload = {
                "reference": base_graph.reference,
                "BaseLifeCyle": base_spec.model_dump(), # TODO rename key!
                "results": results_for_graph,
            }
            case_path.write_text(json.dumps(case_payload, indent=2), encoding="utf-8")

            case_key = f"{base_spec.truck.id}__{base_spec.scenario}__{year}"
            cases_index[case_key] = {
                "file": str(case_path.relative_to(out)),
                "truck_id": str(base_spec.truck.id),
                "scenario": str(base_spec.scenario),
                "year": int(year),
            }

            # append aggregated rows (one line per node x method)
            rows = iter_result_rows(
                results=results_for_graph,
                truck_id=base_spec.truck.id,
                scenario=base_spec.scenario,
                year=year,
                country="GLO",
                scope="global",
                case_file=str(case_path.relative_to(out)),
                reference_node=str(base_graph.reference),
                node_codes_to_name_role=node_codes_to_name_role
            )
            append_jsonl(agg_jsonl, rows)


        for full_graph in full_graphs:
            node_codes = [n.code for n in full_graph.nodes]

            results_for_graph = {m: {c: all_results[m][c] for c in node_codes} for m in all_results}

            full_spec = full_cases[full_graph.full_spec_id]
            base_spec = base_cases[full_graph.base_graph.base_spec_id]
            filename = slugify_filename(
                f"results_{base_spec.truck.id}_{full_spec.country}_{base_spec.scenario}_{year}.json"
            )
            case_path = out_cases / f"case_{filename}"

            case_payload = {
                "reference": full_graph.reference,
                "TruckLifeCycle": full_spec.model_dump(), # TODO rename key!
                "results": results_for_graph,
            }
            case_path.write_text(json.dumps(case_payload, indent=2), encoding="utf-8")

            # case index entry (lets you jump from aggregate -> the original case json)
            case_key = f"{base_spec.truck.id}__{base_spec.scenario}__{full_spec.country}__{year}"
            cases_index[case_key] = {
                "file": str(case_path.relative_to(out)),
                "truck_id": str(base_spec.truck.id),
                "scenario": str(base_spec.scenario),
                "country": str(full_spec.country),
                "year": int(year),
            }

            # append aggregated rows (one line per node x method)
            rows = iter_result_rows(
                results=results_for_graph,
                truck_id=base_spec.truck.id,
                scenario=base_spec.scenario,
                year=year,
                country=full_spec.country,
                scope="country",
                case_file=str(case_path.relative_to(out)),
                reference_node=str(full_graph.reference),
                node_codes_to_name_role=node_codes_to_name_role
            )
            append_jsonl(agg_jsonl, rows)


    print(f"  - Completed processing of all years in {time.time() - start_time} seconds.")
    print(f"  - Total writing time: {writing_time} seconds.")
    print(f"  - Total running time: {running_time} seconds.")

    # write index file
    write_cases_index(out / "cases_index.json", cases_index)

    # OPTIONAL: convert JSONL -> Parquet (fast for later analysis)
    try:
        finalize_parquet(agg_jsonl, out / "results_long.parquet")
    except Exception as e:
        (out / "aggregation_warning.txt").write_text(
            f"Could not write Parquet. JSONL is still usable.\nError: {e}\n",
            encoding="utf-8",
        )

    print("Done running pLCA")
    return "OK"
