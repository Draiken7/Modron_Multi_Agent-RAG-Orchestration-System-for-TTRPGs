from langgraph.graph import END, StateGraph

from src.env import Nodes
from src.graph.graph_edges import route_phase_1, route_phase_2, route_retrieval
from src.graph.graph_registry import PipelineRegistry
from src.graph.graph_state import GameMasterState
from src.modron_logger import get_graph_logger

logger = get_graph_logger(__name__)


def build_graph(models, db):
    """
    Put Modron's agents together into one graph. Called once, when the server starts.
    """
    workers = PipelineRegistry(modelDispenser=models, db=db).workers
    workflow = StateGraph(GameMasterState)

    # Phase 1: understand the question and find the rules
    workflow.add_node(Nodes.ROUTER, workers.router_worker)
    workflow.add_node(Nodes.RCRITIC, workers.critic_worker)
    workflow.add_node(Nodes.RFAIL, workers.routerfail_worker)
    workflow.add_node(Nodes.RETRIEVER, workers.retriever_worker)
    workflow.add_node(Nodes.SUMMARY, workers.summarizer_worker)

    # Phase 2: answer, check the answer, and recover if it was wrong
    workflow.add_node(Nodes.GAMEMASTER, workers.gm_worker)
    workflow.add_node(Nodes.GMCRITIC, workers.gmcritic_worker)
    workflow.add_node(Nodes.GMFAIL, workers.gmfail_worker)
    workflow.add_node(Nodes.SYSTEMCA, workers.systemca_worker)
    workflow.add_node(Nodes.KEYEXPD, workers.keyexpansion_worker)
    workflow.add_node(Nodes.HYDE, workers.hyde_worker)
    workflow.add_node(Nodes.MEMORY, workers.memory_worker)

    # Phase 1 routes
    workflow.set_entry_point(Nodes.ROUTER)
    workflow.add_edge(Nodes.ROUTER, Nodes.RCRITIC)
    workflow.add_conditional_edges(Nodes.RCRITIC, route_phase_1)
    workflow.add_edge(Nodes.RFAIL, Nodes.RETRIEVER)
    workflow.add_conditional_edges(Nodes.RETRIEVER, route_retrieval)

    # Phase 2 routes
    workflow.add_edge(Nodes.GAMEMASTER, Nodes.GMCRITIC)
    workflow.add_conditional_edges(Nodes.GMCRITIC, route_phase_2)
    workflow.add_edge(Nodes.SYSTEMCA, Nodes.KEYEXPD)
    workflow.add_edge(Nodes.KEYEXPD, Nodes.RETRIEVER)
    workflow.add_edge(Nodes.HYDE, Nodes.RETRIEVER)

    # Every answer goes through memory before finishing
    workflow.add_edge(Nodes.SUMMARY, Nodes.MEMORY)
    workflow.add_edge(Nodes.GMFAIL, Nodes.MEMORY)
    workflow.add_edge(Nodes.MEMORY, END)

    graph = workflow.compile()
    logger.info("[SYSTEM] Graph Ready.")
    return graph