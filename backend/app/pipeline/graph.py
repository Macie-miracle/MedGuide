"""LangGraph wiring: collect -> extract -> verify -> classify -> summarize -> publish
[-> trend on daily runs]. The recall fast lane skips the trend step."""

from functools import partial

from langgraph.graph import END, START, StateGraph

from app.models.enums import RunKind
from app.pipeline import nodes
from app.pipeline.nodes import PipelineState, RunContext

STEPS = ("collect", "extract", "verify", "classify", "summarize", "publish")


def build_graph(ctx: RunContext):
    g = StateGraph(PipelineState)
    for name in STEPS:
        g.add_node(name, partial(getattr(nodes, name), ctx))
    g.add_node("trend", partial(nodes.trend, ctx))
    g.add_edge(START, STEPS[0])
    for a, b in zip(STEPS, STEPS[1:], strict=False):
        g.add_edge(a, b)
    g.add_conditional_edges(
        "publish",
        lambda _state: "trend" if ctx.run.kind == RunKind.daily else END,
        {"trend": "trend", END: END},
    )
    g.add_edge("trend", END)
    return g.compile()
