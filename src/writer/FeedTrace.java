package writer;

import agent.Agent;
import agent.PostCash;
import constants.Const;
import java.io.BufferedWriter;
import java.io.IOException;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.zip.GZIPOutputStream;

/** Records actual feed impressions and the follow state at intervention onset. */
public final class FeedTrace implements AutoCloseable {
    public static final int FIRST_STEP = 19001;

    private final Path directory;
    private final BufferedWriter events;

    public FeedTrace(Path directory) throws IOException {
        this.directory = directory;
        events = new BufferedWriter(new OutputStreamWriter(
                new GZIPOutputStream(Files.newOutputStream(directory.resolve("feed_trace.csv.gz"))),
                StandardCharsets.UTF_8));
        events.write("event,step,viewer_id,author_id,sender_id,opinion_distance,comfortable\n");
    }

    public void recordRead(int step, Agent viewer, PostCash.Delivery delivery) throws IOException {
        double distance = Math.abs(viewer.getOpinion() - delivery.post().getPostOpinion());
        events.write("read," + step + "," + viewer.getId() + "," + delivery.post().getPostUserId()
                + "," + delivery.senderId() + "," + distance + ","
                + (distance < Const.MINIMUM_BC ? 1 : 0) + "\n");
    }

    public void recordUnfollow(int step, int viewerId, int targetId) throws IOException {
        events.write("unfollow," + step + "," + viewerId + ",," + targetId + ",,\n");
    }

    public void recordOnset(Agent[] agents, int targetId) throws IOException {
        try (BufferedWriter onset = Files.newBufferedWriter(directory.resolve("feed_onset.csv"))) {
            onset.write("viewer_id,target_id,opinion,post_probability,follows_target\n");
            for (Agent agent : agents) {
                onset.write(agent.getId() + "," + targetId + "," + agent.getOpinion()
                        + "," + agent.getPostProb() + "," + (agent.getFollowList()[targetId] ? 1 : 0) + "\n");
            }
        }
    }

    @Override
    public void close() throws IOException {
        events.close();
    }
}
