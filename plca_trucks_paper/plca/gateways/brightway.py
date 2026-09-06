from typing import Protocol, Any, Iterable

import time
from functools import lru_cache
import numpy as np

import bw2data as bd
import bw2calc as bc

from plca.domain.my_dataclasses import Node

class Exchange(Protocol):
    def delete(self) -> None: ...

class BWAct(Protocol):
    def __getitem__(self, key: str) -> Any: ...
    def get(self, key: str, default: Any | None = ...) -> Any: ...

    def technosphere(self) -> Iterable[Exchange]: ...
    def biosphere(self) -> Iterable[Exchange]: ...
    def production(self) -> Iterable[Exchange]: ...



@lru_cache(maxsize=None)
def _index_by_name_loc(db_name: str) -> dict[tuple[str, str|None], BWAct]:
    db = bd.Database(db_name)
    idx = {}
    for a in db:
        idx[(a["name"], a.get("location"))] = a
    return idx

def find_act(db_name: str, name: str, location: str | None = None) -> BWAct: #TODO work on this!
    idx = _index_by_name_loc(db_name)
    if location is None:
        # if no location, try unique match by name
        matches = [act for (nm, loc), act in idx.items() if nm == name]
        if len(matches) == 1:
            return matches[0]
        raise KeyError(f"Ambiguous name='{name}' in '{db_name}', specify location")
    try:
        return idx[(name, location)]
    except KeyError:
        raise KeyError(f"No activity '{name}' with location='{location}' in '{db_name}'")


def find_act_by_code(db_name: str, code: str) -> BWAct:
    db = bd.Database(db_name)
    try:
        return db.get(code)
    except KeyError:
        raise KeyError(f"No activity with code='{code}' in '{db_name}'")


def _clear_exchanges(act: BWAct) -> None:
    # Delete all exchanges attached to this activity
    for exc in list(act.technosphere()):
        exc.delete()
    for exc in list(act.biosphere()):
        exc.delete()
    for exc in list(act.production()):
        exc.delete()


def write_foreground(nodes: list[Node], fg_db_name: str, subcomp_db_name: str) -> str:
    print(f"  -     Start writing foreground db for {len(nodes)} nodes.")
    # Always create fresh database!
    if fg_db_name in bd.databases:
        print(f"  -         Deleting old database...")
        del bd.databases[fg_db_name]
        print(f"  -         Deletion complete.")

    fg = bd.Database(fg_db_name)
    fg.register()

    # index existing by (db, code) and by name for quick fg linking
    name2act = {}

    # 1) create nodes
    for node in nodes:
        code = node.code
        assert (fg.name, code) not in fg, f"Duplicated nodes! {fg.name}, {code}"
        act = fg.new_activity(code=code)
        act["name"] = code
        act["unit"] = node.unit
        act["reference product"] = code
        act["type"] = "process"
        act["location"] = "GLO"              # TODO add true location!
        act.save()
        # reset exchanges
        _clear_exchanges(act)
        name2act[code] = act

    # 2) add production exchanges (1 unit each)
    for node in nodes:
        act = name2act[node.code]
        act.new_exchange(
            input=act.key, amount=1.0, type="production"
        ).save()

    start_writing_time = time.time()
    idx = 0
    # 3) add technosphere exchanges
    for node in nodes:
        idx += 1
        act = name2act[node.code]
        for ex in node.exchanges:
            if ex.kind == "fg":
                target_name = ex.target  # type: ignore
                tgt = name2act.get(target_name)
                if not tgt:
                    if not subcomp_db_name:
                        raise KeyError(
                            f"FG node '{target_name}' not found in graph and no fg_external_db provided"
                        )
                    tgt = find_act_by_code(subcomp_db_name, target_name)

                act.new_exchange(
                    input=tgt.key,
                    amount=float(ex.amount),
                    type="technosphere"
                ).save()

            elif ex.kind == "biosphere":
                # ex.target should be a canonical input key (db, code) or an object with .key
                act.new_exchange(
                    input=ex.target,
                    amount=float(ex.amount),
                    type="biosphere"
                ).save()

            else:  # "bg"
                t = ex.target
                if isinstance(t, tuple) and len(t) == 2:
                    db, nm = t  # type: Tuple[str, str]
                    bg = find_act(db, nm, None)
                elif isinstance(t, tuple) and len(t) == 3:
                    db, nm, loc = t  # type: Tuple[str, str, str]
                    bg = find_act(db, nm, loc)
                else:
                    raise TypeError(
                        f"BG target must be (db,name) or (db,name,location), got: {t!r}"
                    )

                act.new_exchange(
                    input=bg.key,
                    amount=float(ex.amount),
                    type="technosphere"
                ).save()
        if idx % 500 == 0 or idx == len(nodes):
            print(f"  -         Done writing {idx}/{len(nodes)} nodes in {time.time() - start_writing_time} seconds.")

    fg.process()
    return str(fg.name)


def chunks(lst, n):
    for i in range(0, len(lst), n):
        yield lst[i:i+n]


def _get_ordinal_suffix(n: int) -> str:
    """Return the proper ordinal suffix for a number (1st, 2nd, 3rd, 4th, etc.)."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return suffix


def run_nodes_all_methods_multilca(fg_db: str, node_codes: list[str], methods, node_chunk=300, method_chunk=4):
    run_time = time.time()
    num_method_chunks = (len(methods) + method_chunk - 1) // method_chunk  # Ceiling division
    print(f"  -     Running multiLCA on {len(node_codes)} nodes, split into {num_method_chunks} method-chunks.")
    db = bd.Database(fg_db)
    all_out = {}

    method_chunk_idx = 0
    for m_chunk in chunks(methods, method_chunk):
        method_chunk_idx += 1
        suffix = _get_ordinal_suffix(method_chunk_idx)
        print(f"  -         Beginning {method_chunk_idx}{suffix} method-chunk.")
        impact_categories = [tuple(m) for m in m_chunk]
        method_config = bc.MethodConfig(impact_categories=impact_categories)
        method_config_dict = {"impact_categories": impact_categories}

        # init output dicts for these methods
        for m in m_chunk:
            all_out.setdefault(" - ".join(m), {})

        method_chunk_start = time.time()
        node_chunk_idx = 0
        for n_chunk in chunks(node_codes, node_chunk):
            node_chunk_idx += 1
            id_by_code = {c: db.get(code=c).id for c in n_chunk}
            demands = {c: {i: 1.0} for c, i in id_by_code.items()}

            data_objs = bd.get_multilca_data_objs(demands, method_config_dict)
            mlca = bc.MultiLCA(demands=demands, method_config=method_config, data_objs=data_objs)

            mlca.lci()
            mlca.lcia()

            for m in impact_categories:
                mk = " - ".join(m)
                for code in n_chunk:
                    all_out[mk][code] = float(mlca.scores[(m, code)])

            nodes_done = node_chunk_idx * node_chunk
            print(f"  -             Finished {nodes_done}/{len(node_codes)} nodes in this method-chunk in {time.time() - method_chunk_start:.2f} seconds.")
        methods_done = method_chunk_idx * method_chunk
        print(f"  -         Finished {methods_done}/{len(methods)} methods in this chunk in {time.time() - method_chunk_start:.2f} seconds.")

    total_time = time.time() - run_time
    print(f"  -     Finished running multiLCA in {total_time:.2f} seconds.")
    return all_out
