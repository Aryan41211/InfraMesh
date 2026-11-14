"""P0 feasibility experiment: NetworkX road graph (MVP transport domain).

Uses a small synthetic road graph — no external dataset download.
Validates static graph construction, closures, and shortest-path routing.
"""
import networkx as nx

# Build a small synthetic road graph (MVP: static graph, not traffic simulation)
G = nx.Graph()
edges = [
    ("A", "B", {"length_m": 300, "road_type": "residential"}),
    ("B", "C", {"length_m": 450, "road_type": "arterial"}),
    ("C", "D", {"length_m": 200, "road_type": "residential"}),
    ("A", "D", {"length_m": 900, "road_type": "arterial"}),
    ("B", "E", {"length_m": 600, "road_type": "residential"}),
    ("E", "D", {"length_m": 250, "road_type": "residential"}),
]
G.add_edges_from(edges)

print("NetworkX road graph:")
print("  nodes:", G.number_of_nodes())
print("  edges:", G.number_of_edges())

# Baseline shortest path
path = nx.shortest_path(G, source="A", target="D", weight="length_m")
length = nx.shortest_path_length(G, source="A", target="D", weight="length_m")
print("  shortest path A->D:", path, "length_m:", length)

# Apply a road closure (remove edge B-C) and recompute
G2 = G.copy()
G2.remove_edge("B", "C")
path2 = nx.shortest_path(G2, source="A", target="D", weight="length_m")
length2 = nx.shortest_path_length(G2, source="A", target="D", weight="length_m")
print("  after closure B-C: path A->D:", path2, "length_m:", length2)

# Reachability / connectivity
print("  graph connected:", nx.is_connected(G2))
print("NETWORKX EXPERIMENT: PASS")
