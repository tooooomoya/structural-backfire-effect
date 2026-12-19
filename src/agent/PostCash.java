package agent;

import rand.randomGenerator;

public class PostCash {
    public record Delivery(Post post, int senderId) {}

    private int maxNumOfPostCash;
    private Delivery[] postQueue;
    private int size;

    public PostCash(int maxNumOfPostCash){
        this.maxNumOfPostCash = maxNumOfPostCash;
        this.postQueue = new Delivery[maxNumOfPostCash];
        this.size = 0;
    }

    public void reset() {
        for (int i = 0; i < size; i++) {
            postQueue[i] = null;
        }
        size = 0;
    }

    public void shuffle() {
        for (int i = size - 1; i > 0; i--) {
            int j = randomGenerator.get().nextInt(i + 1);
            Delivery temp = postQueue[i];
            postQueue[i] = postQueue[j];
            postQueue[j] = temp;
        }
    }
    

    public void addPost(Delivery delivery) {
        if (size < maxNumOfPostCash) {
            postQueue[size] = delivery;
            size++;
        } else {
            // LIFO
            for (int i = 1; i < maxNumOfPostCash; i++) {
                postQueue[i - 1] = postQueue[i];
            }
            postQueue[maxNumOfPostCash - 1] = delivery;
        }
    }

    public Delivery getDelivery(int index) {
        if (index < 0 || index >= size) {
            throw new IndexOutOfBoundsException("Index out of range.");
        }
        return postQueue[index];
    }

    public int getSize() {
        return size;
    }

}
