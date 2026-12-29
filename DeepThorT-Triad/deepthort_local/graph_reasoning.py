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


def checked_relationships(nodes,edges,source,target,result):
    """Independently check the complete structural result, not only path edges."""
    from collections import deque
    if (not isinstance(result,dict) or set(result)!={'status','path','reachable','acyclic','evidence_scope'}
            or result['evidence_scope']!='supplied_edges_only' or type(result['acyclic']) is not bool):
        raise ValueError('Unexpected relationship result')
    adjacency={node:set() for node in nodes}
    for first,second in edges:adjacency[first].add(second)
    distances={source:0};pending=deque([source])
    while pending:
        current=pending.popleft()
        for after in adjacency[current]:
            if after not in distances:
                distances[after]=distances[current]+1;pending.append(after)
    indegree=dict.fromkeys(nodes,0)
    for successors in adjacency.values():
        for node in successors:indegree[node]+=1
    pending=deque(node for node in nodes if not indegree[node]);count=0
    while pending:
        current=pending.popleft();count+=1
        for after in adjacency[current]:
            indegree[after]-=1
            if not indegree[after]:pending.append(after)
    if result['reachable']!=sorted(set(distances)-{source}) or result['acyclic']!=(count==len(nodes)):
        raise ValueError('Relationship reachability or cycle claim disagrees with independent graph calculation')
    path=result['path']
    if target not in distances:
        if path is not None or result['status']!='no_path':raise ValueError('Invalid missing path result')
    else:
        if (result['status']!='path_found' or not isinstance(path,list) or not path
                or any(not isinstance(node,str) or node not in adjacency for node in path)
                or path[0]!=source or path[-1]!=target):
            raise ValueError('Invalid relationship path')
        if any(second not in adjacency[first] for first,second in zip(path,path[1:])):
            raise ValueError('Relationship path contains an unobserved edge')
        if len(path)!=distances[target]+1:
            raise ValueError('Relationship path is not a shortest path')
    return result
