"""Scene-graph-specific validation checks."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from .reachability import all_reachable_from, is_reachable

if TYPE_CHECKING:
    from .core import Graph


def check_connection_implies_spatial(graph: "Graph") -> list[str]:
    """Verify that every connection edge has a corresponding spatial_relationship edge."""
    errors: list[str] = []
    for edge in graph.edges:
        if edge.type != "connection":
            continue
        spatial_edges = graph.get_edges_between(edge.source, edge.target, "spatial_relationship")
        reverse_spatial = graph.get_edges_between(edge.target, edge.source, "spatial_relationship")
        if not spatial_edges and not reverse_spatial:
            errors.append(
                f"Connection edge '{edge.source}' -> '{edge.target}' has no corresponding spatial_relationship edge."
            )
    return errors


def check_spawn_end_points(graph: "Graph") -> list[str]:
    """Verify exactly one spawn point and one end point exist."""
    errors: list[str] = []

    spawn_nodes = graph.get_nodes_with_property("is_spawn", True)
    if not spawn_nodes:
        spawn_nodes = graph.get_nodes_by_type("spawn")
    if len(spawn_nodes) == 0:
        errors.append("No spawn point found. Mark one node with is_spawn=True or type='spawn'.")
    elif len(spawn_nodes) > 1:
        ids = [n.id for n in spawn_nodes]
        errors.append(f"Multiple spawn points found: {ids}. There should be exactly one.")

    end_nodes = graph.get_nodes_with_property("is_end", True)
    if not end_nodes:
        end_nodes = graph.get_nodes_by_type("end")
    if len(end_nodes) == 0:
        errors.append("No end point found. Mark one node with is_end=True or type='end'.")
    elif len(end_nodes) > 1:
        ids = [n.id for n in end_nodes]
        errors.append(f"Multiple end points found: {ids}. There should be exactly one.")

    return errors


def check_all_landmarks_reachable(graph: "Graph", edge_type: str = "connection") -> list[str]:
    """Verify all landmark nodes are reachable from spawn via connection edges."""
    errors: list[str] = []

    spawn_nodes = graph.get_nodes_with_property("is_spawn", True)
    if not spawn_nodes:
        spawn_nodes = graph.get_nodes_by_type("spawn")
    if not spawn_nodes:
        errors.append("Cannot check reachability: no spawn point defined.")
        return errors

    spawn_id = spawn_nodes[0].id
    reachable = all_reachable_from(graph, spawn_id, [edge_type])
    reachable.add(spawn_id)

    unreachable = graph.get_all_node_ids() - reachable
    if unreachable:
        errors.append(
            f"Nodes unreachable from spawn '{spawn_id}' via '{edge_type}' edges: {sorted(unreachable)}"
        )

    return errors


def check_spawn_can_reach_end(graph: "Graph", edge_type: str = "connection") -> list[str]:
    """Verify spawn can reach end via connection edges."""
    errors: list[str] = []

    spawn_nodes = graph.get_nodes_with_property("is_spawn", True)
    if not spawn_nodes:
        spawn_nodes = graph.get_nodes_by_type("spawn")
    end_nodes = graph.get_nodes_with_property("is_end", True)
    if not end_nodes:
        end_nodes = graph.get_nodes_by_type("end")

    if not spawn_nodes or not end_nodes:
        errors.append("Cannot check spawn->end reachability: missing spawn or end node.")
        return errors

    spawn_id = spawn_nodes[0].id
    end_id = end_nodes[0].id

    if not is_reachable(graph, spawn_id, end_id, [edge_type]):
        errors.append(
            f"End point '{end_id}' is NOT reachable from spawn '{spawn_id}' via '{edge_type}' edges."
        )

    return errors


def check_outside_connections(graph: "Graph") -> list[str]:
    """For inner layout graphs: verify Connect-with-Outside nodes link to Outside nodes."""
    errors: list[str] = []

    outside_nodes = graph.get_nodes_with_property("is_outside", True)
    if not outside_nodes:
        outside_nodes = graph.get_nodes_by_type("outside")

    connect_outside_nodes = graph.get_nodes_with_property("connect_with_outside", True)

    if not connect_outside_nodes:
        errors.append("No node with 'connect_with_outside=True' property found. At least one is required.")
        return errors

    for node in connect_outside_nodes:
        neighbors = graph.get_neighbors(node.id)
        predecessors = graph.get_predecessors(node.id)
        all_connected = neighbors | predecessors
        outside_ids = {n.id for n in outside_nodes}
        if not all_connected & outside_ids:
            errors.append(
                f"Node '{node.id}' has connect_with_outside=True but no edge to/from any Outside node."
            )

    for node in outside_nodes:
        neighbors = graph.get_neighbors(node.id)
        predecessors = graph.get_predecessors(node.id)
        all_connected = neighbors | predecessors
        cwo_ids = {n.id for n in connect_outside_nodes}
        if not all_connected & cwo_ids:
            errors.append(
                f"Outside node '{node.id}' has no edge to/from any Connect-with-Outside node."
            )

    return errors


def check_no_isolated_spaces(graph: "Graph") -> list[str]:
    """Verify every node has at least one edge (incoming or outgoing)."""
    errors: list[str] = []
    for node_id in graph.get_all_node_ids():
        outgoing = graph.get_edges_from(node_id)
        incoming = graph.get_edges_to(node_id)
        if not outgoing and not incoming:
            errors.append(f"Node '{node_id}' is completely isolated (no edges).")
    return errors


def check_world_span_caps(graph: "Graph") -> list[str]:
    """Verify world_span doesn't exceed hard caps based on landmark count."""
    errors: list[str] = []

    span = graph.metadata.get("world_span")
    if not span:
        errors.append("Missing 'world_span' in graph metadata.")
        return errors

    width = span.get("width_m", 0)
    height = span.get("height_m", 0)
    n = len(graph.nodes)

    if n <= 7:
        max_w, max_h = 2000, 2000
    elif n <= 12:
        max_w, max_h = 3000, 2500
    elif n <= 18:
        max_w, max_h = 4000, 3500
    else:
        max_w, max_h = 6000, 5000

    if width > max_w or height > max_h:
        errors.append(
            f"world_span {width}x{height}m exceeds hard cap {max_w}x{max_h}m for {n} landmarks."
        )

    return errors


def check_nn_distances(graph: "Graph") -> list[str]:
    """Verify nearest-neighbor distances are within acceptable range."""
    errors: list[str] = []

    positions: list[tuple[str, float, float]] = []
    for node in graph.nodes.values():
        pos = node.properties.get("position")
        if pos and "x" in pos and "z" in pos:
            positions.append((node.id, float(pos["x"]), float(pos["z"])))

    if len(positions) < 2:
        return errors

    n = len(positions)
    if n <= 7:
        nn_min, nn_max = 150, 350
    elif n <= 12:
        nn_min, nn_max = 200, 450
    else:
        nn_min, nn_max = 250, 600

    for i, (id_i, xi, zi) in enumerate(positions):
        min_dist = float("inf")
        for j, (_, xj, zj) in enumerate(positions):
            if i == j:
                continue
            d = math.sqrt((xi - xj) ** 2 + (zi - zj) ** 2)
            if d < min_dist:
                min_dist = d
        if min_dist < nn_min:
            errors.append(
                f"Landmark '{id_i}' NN distance {min_dist:.0f}m < minimum {nn_min}m for {n} landmarks."
            )
        elif min_dist > nn_max:
            errors.append(
                f"Landmark '{id_i}' NN distance {min_dist:.0f}m > maximum {nn_max}m for {n} landmarks."
            )

    return errors


def check_span_utilization(graph: "Graph") -> list[str]:
    """Verify landmarks occupy at least 60% of the world_span area."""
    errors: list[str] = []

    span = graph.metadata.get("world_span")
    if not span:
        return errors

    span_w = span.get("width_m", 0)
    span_h = span.get("height_m", 0)
    if span_w == 0 or span_h == 0:
        return errors

    xs: list[float] = []
    zs: list[float] = []
    for node in graph.nodes.values():
        pos = node.properties.get("position")
        if pos and "x" in pos and "z" in pos:
            xs.append(float(pos["x"]))
            zs.append(float(pos["z"]))

    if len(xs) < 2:
        return errors

    bbox_w = max(xs) - min(xs)
    bbox_h = max(zs) - min(zs)
    utilization = (bbox_w * bbox_h) / (span_w * span_h)

    if utilization < 0.60:
        errors.append(
            f"Span utilization {utilization:.0%} < 60%. Landmark bbox {bbox_w:.0f}x{bbox_h:.0f}m "
            f"in span {span_w}x{span_h}m. Tighten world_span to bbox * 1.2."
        )

    return errors


def check_elevation_relief(graph: "Graph") -> list[str]:
    """Verify total elevation relief is at least 300m and at most 800m."""
    errors: list[str] = []

    elevations: list[float] = []
    for node in graph.nodes.values():
        pos = node.properties.get("position")
        if pos and "y" in pos:
            elevations.append(float(pos["y"]))

    if len(elevations) < 2:
        return errors

    relief = max(elevations) - min(elevations)
    if relief < 300:
        errors.append(
            f"Elevation relief {relief:.0f}m < minimum 300m "
            f"(highest {max(elevations):.0f}m, lowest {min(elevations):.0f}m)."
        )
    if relief > 800:
        errors.append(
            f"Elevation relief {relief:.0f}m > maximum 800m "
            f"(highest {max(elevations):.0f}m, lowest {min(elevations):.0f}m). "
            f"ARPG worlds use compressed elevation: 300-800m total relief. "
            f"Reduce extreme peaks or raise valleys to fit within this range."
        )

    return errors


def check_spaces_reachable_from_entrance(graph: "Graph") -> list[str]:
    """Verify all non-Outside nodes are reachable from a Connect-with-Outside node (undirected)."""
    errors: list[str] = []

    connect_outside_nodes = graph.get_nodes_with_property("connect_with_outside", True)
    outside_nodes = graph.get_nodes_with_property("is_outside", True)
    if not outside_nodes:
        outside_nodes = graph.get_nodes_by_type("outside")

    if not connect_outside_nodes:
        errors.append("No Connect-with-Outside node to check reachability from.")
        return errors

    # Build undirected adjacency
    adj: dict[str, set[str]] = {nid: set() for nid in graph.nodes}
    for edge in graph.edges:
        adj[edge.source].add(edge.target)
        adj[edge.target].add(edge.source)

    # BFS from all connect_outside nodes
    reachable: set[str] = set()
    queue = list(n.id for n in connect_outside_nodes)
    for start in queue:
        if start in reachable:
            continue
        stack = [start]
        while stack:
            current = stack.pop()
            if current in reachable:
                continue
            reachable.add(current)
            for neighbor in adj.get(current, set()):
                if neighbor not in reachable:
                    stack.append(neighbor)

    outside_ids = {n.id for n in outside_nodes}
    non_outside_nodes = graph.get_all_node_ids() - outside_ids
    unreachable = non_outside_nodes - reachable

    if unreachable:
        errors.append(
            f"Nodes unreachable from any entrance (Connect-with-Outside): {sorted(unreachable)}"
        )

    return errors
