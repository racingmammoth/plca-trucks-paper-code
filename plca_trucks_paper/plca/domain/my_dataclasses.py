from dataclasses import dataclass, field
from typing import List, Literal, Tuple, Union

# TODO think if this can be simplified! Maybe kind and target can be merged? But probably do it only after having a working version and after having serialized subcomponents to csv.
Bg2 = Tuple[str, str]  # (db, name)
Bg3 = Tuple[str, str, str]  # (db, name, location)
Fg = str  # foreground target by name
Target = Union[Fg, Bg2, Bg3]
Kind = Literal["bg", "fg", "biosphere"]

@dataclass
class Exchange:
    kind: Kind
    target: Target
    amount: float


@dataclass
class Node:
    code: str
    name: str
    role: str # production, eol, maintenance etc.
    unit: str
    exchanges: List[Exchange] = field(default_factory=list)


@dataclass
class BaseCaseGraph:
    base_spec_id: str
    nodes: List[Node]
    reference: str


@dataclass
class FullCaseGraph:
    full_spec_id: str
    base_graph: BaseCaseGraph
    nodes: List[Node]
    reference: str
