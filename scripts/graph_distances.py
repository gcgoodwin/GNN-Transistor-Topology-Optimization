"""Reproduce graph-distance diagnostics for the regenerated CDL inputs."""
import csv
from collections import defaultdict, deque
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'topology_generation'))
from topcell_expand.topology_permutator import parse_cdl

def metrics(devices):
    graph=defaultdict(set)
    for device in devices:
        a=('T',device.name)
        for net in (device.gate,device.source,device.drain):
            b=('N',net)
            graph[a].add(b); graph[b].add(a)
    all_distances=[]; transistor_distances=[]
    for start in graph:
        distance={start:0}; queue=deque([start])
        while queue:
            v=queue.popleft()
            for u in graph[v]:
                if u not in distance:
                    distance[u]=distance[v]+1;queue.append(u)
        if len(distance)!=len(graph):
            raise ValueError('Disconnected graph: diameter not finite')
        all_distances.extend(d for node,d in distance.items() if node!=start)
        if start[0]=='T':
            transistor_distances.extend(d for node,d in distance.items() if node[0]=='T' and node!=start)
    return dict(nodes=len(graph),edges=sum(map(len,graph.values()))//2,
                diameter=max(all_distances),mean_shortest_path=round(sum(all_distances)/len(all_distances),6),
                transistor_pairs_within_2=round(sum(d<=2 for d in transistor_distances)/len(transistor_distances),6),
                transistor_pairs_within_4=round(sum(d<=4 for d in transistor_distances)/len(transistor_distances),6))

def main():
    with (ROOT/'datasets/regenerated/index.csv').open(newline='') as f:
        index=list(csv.DictReader(f))
    rows=[]
    for r in index:
        p=ROOT/'datasets/regenerated'/r['dataset']/r['family']/(r['candidate']+'.cdl')
        _,devices=parse_cdl(p.read_text())
        rows.append(dict(dataset=r['dataset'],family=r['family'],candidate=r['candidate'],**metrics(devices),manifest_match=r['original_manifest_match']))
    writer=csv.DictWriter(sys.stdout,fieldnames=list(rows[0]),lineterminator='\n')
    writer.writeheader();writer.writerows(rows)
if __name__=='__main__':main()
