"""Read-only structural reasoning over already verified relationship edges."""
from importlib.metadata import version

def relationships(nodes,edges,source,target):
    import networkx as nx
    if version('networkx')!='3.5':raise RuntimeError('Unexpected graph library version')
    if not isinstance(nodes,list) or not 1<=len(nodes)<=10000 or any(not isinstance(n,str) or not n for n in nodes) or len(set(nodes))!=len(nodes):
        raise ValueError('Unique known node identifiers required')
    known=set(nodes)
    if source not in known or target not in known or not isinstance(edges,list) or len(edges)>100000:
        raise ValueError('Unknown graph endpoints or invalid edge list')
    graph=nx.DiGraph()
    graph.add_nodes_from(nodes)
    for edge in edges:
        if not isinstance(edge,(list,tuple)) or len(edge)!=2 or any(not isinstance(n,str) or n not in known for n in edge):
            raise ValueError('Edges must join known nodes')
        graph.add_edge(*edge)
    try:path=nx.shortest_path(graph,source,target)
    except nx.NetworkXNoPath:path=None
    return {'status':'path_found' if path is not None else 'no_path','path':path,
            'reachable':sorted(nx.descendants(graph,source)),
            'acyclic':nx.is_directed_acyclic_graph(graph),
            'evidence_scope':'supplied_edges_only'}
