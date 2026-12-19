package network;

import agent.Agent;
import java.util.*;
import rand.randomGenerator;

public class BarabasiAlbertNetwork extends Network {
    private int m;

    public BarabasiAlbertNetwork(int size, int m) {
        super(size);
        this.m = m;
    }

    @Override
    public void makeNetwork(Agent[] agentSet) {
        System.out.println("start making Barabasi-Albert network");

        List<Integer> degreePool = new ArrayList<>();

        int n = getSize();
        
        int initialNodes = m + 1;
        if (initialNodes > n) initialNodes = n;

        // Initial seed: bidirectional complete subgraph so all seed nodes start
        // with equal total-degree weight in the pool.
        for (int i = 0; i < initialNodes; i++) {
            for (int j = i + 1; j < initialNodes; j++) {
                addEdge(i, j);
                addEdge(j, i);
                // each undirected pair contributes +1 total-degree to both endpoints
                degreePool.add(i);
                degreePool.add(j);
            }
        }

        // Grow: newNode follows m targets chosen by total-degree PA.
        // Both newNode (out-degree++) and target (in-degree++) enter the pool,
        // so new nodes are reachable from birth — this recovers gamma = 3.
        for (int newNode = initialNodes; newNode < n; newNode++) {
            Set<Integer> targets = new HashSet<>();

            while (targets.size() < this.m) {
                if (degreePool.isEmpty()) break;
                int candidate = degreePool.get(randomGenerator.get().nextInt(degreePool.size()));
                if (candidate != newNode && !targets.contains(candidate)) {
                    targets.add(candidate);
                }
            }

            for (int target : targets) {
                addEdge(newNode, target); // directed: newNode follows target only
                degreePool.add(newNode);  // newNode's out-degree++ → stays visible for future arrivals
                degreePool.add(target);   // target's in-degree++
            }
        }
    }

    private void addEdge(int u, int v) {
        setEdge(u, v, 1);
    }
}
