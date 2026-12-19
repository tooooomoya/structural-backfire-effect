package rand;

import java.util.Random;

public final class randomGenerator {

    private static Random rand;

    private randomGenerator() {}

    public static void init(int seed) {
        rand = new Random(seed);
    }

    public static Random get() {
        if (rand == null) {
            throw new IllegalStateException("RandomGenerator not initialized");
        }
        return rand;
    }
}
