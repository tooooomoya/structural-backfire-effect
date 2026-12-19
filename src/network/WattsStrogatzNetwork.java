package network;

import agent.Agent;
import rand.randomGenerator;

public class WattsStrogatzNetwork extends Network {
    private int K;
    private double beta;

    public WattsStrogatzNetwork(int size, int K, double beta) {
        super(size);
        this.K = K;
        this.beta = beta;
    }

    @Override
    public void makeNetwork(Agent[] agentSet) {
        System.out.println("start making Watts-Strogatz network");

        int n = getSize();
        int halfK = this.K / 2;

        for (int i = 0; i < n; i++) {
            for (int j = 1; j <= halfK; j++) {
                int neighbor = (i + j) % n;
                setEdge(i, neighbor, 1.0);
            }
        }

        for (int i = 0; i < n; i++) {
            for (int j = 1; j <= halfK; j++) {
                if (randomGenerator.get().nextDouble() < this.beta) {
                    int originalNeighbor = (i + j) % n;

                    removeEdge(i, originalNeighbor);

                    int newNeighbor = -1;
                    boolean found = false;
                    int attempts = 0;
                    while (attempts < n) {
                        int candidate = randomGenerator.get().nextInt(n);
                        if (candidate != i && adjacencyMatrix[i][candidate] == 0) {
                            newNeighbor = candidate;
                            found = true;
                            break;
                        }
                        attempts++;
                    }

                    if (found) {
                        setEdge(i, newNeighbor, 1.0);
                    } else {
                        setEdge(i, originalNeighbor, 1.0);
                    }
                }
            }
        }
    }
}
