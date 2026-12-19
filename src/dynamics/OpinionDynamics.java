package dynamics;

import admin.*;
import agent.*;
import analysis.*;
import constants.Const;
import gephi.*;
import java.io.BufferedWriter;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import config.SimConfig;
import network.*;
import rand.randomGenerator;
import writer.Writer;
import writer.FeedTrace;

public class OpinionDynamics {
    private final int t = Const.MAX_SIMULATION_STEP;
    private final int agentNum = Const.NUM_OF_SNS_USER;
    private Network network;
    private final Agent[] agentSet = new Agent[agentNum];
    private Writer writer;
    private Analysis analyzer;
    private AssertionCheck ASChecker;
    private final String[] resultList = Const.RESULT_LIST;
    private final String folerPath = Const.RESULT_FOLDER_PATH;
    private GraphVisualize gephi;
    private RepostVisualize repostGephi;
    private double connectionProbability = Const.CONNECTION_PROB_OF_RANDOM_NW;
    private AdminOptim admin;
    private int[][] repostNetwork;
    private BufferedWriter targetTrace; // per-step trace of the manipulation target (opened at onset)

    // constructor
    public OpinionDynamics() {
        setFromInitial();
        // setCustomized(); // when start with a existing gexf file
        this.analyzer = new Analysis();
        this.writer = new Writer(folerPath, resultList);
        this.gephi = new GraphVisualize(0.00, agentSet, network);
        this.repostGephi = new RepostVisualize(agentSet);
        this.admin = new AdminOptim(agentNum, network.getAdjacencyMatrix());
        this.repostNetwork = new int[agentSet.length][agentSet.length];
    }

    private void setFromInitial() {
        setNetwork();
        setAgents();
    }

    private void setNetwork() {
        SimConfig cfg = null;
        try {
            cfg = new SimConfig("config.yaml");
        } catch (Exception e) {
            System.err.println("[WARN] Could not read config.yaml (" + e.getMessage() + "), using HolmeKim default");
        }

        if (cfg == null) {
            //this.network = new HolmeKimNetwork(agentNum, 3, 1, 0.3);
            this.network = new RandomNetwork(agentNum, connectionProbability);
        } else {
            System.out.println("[CONFIG] topology=" + cfg.topology + " params=" + cfg.networkParams);
            switch (cfg.topology) {
                case "HolmeKim" -> this.network = new HolmeKimNetwork(agentNum,
                        cfg.getInt("m", 3), cfg.getInt("A", 1), cfg.getDouble("pt", 0.3));
                case "LFR"      -> this.network = new LFRNetwork(agentNum,
                        cfg.getInt("avg_degree", 3), cfg.getInt("max_degree", 50),
                        cfg.getDouble("mu", 0.3), cfg.getDouble("gamma", 2.5),
                        cfg.getDouble("beta", 1.5), cfg.getInt("min_comm", 50), cfg.getInt("max_comm", 250));
                case "DMS"      -> this.network = new DMSNetwork(agentNum,
                        cfg.getInt("m", 3), cfg.getInt("A", 2));
                case "BA"       -> this.network = new BarabasiAlbertNetwork(agentNum,
                        cfg.getInt("m", 3));
                case "CNNR"     -> this.network = new ConnectingNearestNeighborNetwork(agentNum,
                        cfg.getDouble("p", 0.3), cfg.getDouble("r", 0.01));
                case "WS"       -> this.network = new WattsStrogatzNetwork(agentNum,
                        cfg.getInt("K", 4), cfg.getDouble("beta", 0.1));
                case "ER"       -> this.network = new RandomNetwork(agentNum,
                        cfg.getDouble("p", 0.003));
                case "DCSBM"    -> this.network = new DCSBMNetwork(agentNum,
                        cfg.getInt("num_communities", 6), cfg.getDouble("p_in", 0.03),
                        cfg.getDouble("p_out", 0.008), cfg.getDouble("gamma", 2.3),
                        cfg.getInt("avg_degree", 5));
                default -> {
                    System.err.println("[WARN] Unknown topology '" + cfg.topology + "', using HolmeKim");
                    this.network = new HolmeKimNetwork(agentNum, 3, 1, 0.3);
                }
            }
        }

        if (cfg != null) {
            Const.INITIAL_STUBBORNNESS = cfg.getTopDouble("mu",            Const.INITIAL_STUBBORNNESS);
            Const.OPINION_PREVALENCE   = cfg.getTopDouble("epsilon_s",     Const.OPINION_PREVALENCE);
            Const.DELTA_PP             = cfg.getTopDouble("delta_rho",     Const.DELTA_PP);
            Const.BC_DEC_RATE          = cfg.getTopDouble("delta_epsilon",  Const.BC_DEC_RATE);
            // manipulation ablation settings (defaults = submitted model)
            Const.MANIP_SHIFT     = Boolean.parseBoolean(cfg.getTopString("manip_shift", String.valueOf(Const.MANIP_SHIFT)));
            Const.MANIP_RHO_MODE  = Const.RhoMode.valueOf(cfg.getTopString("manip_rho_mode", Const.MANIP_RHO_MODE.name()).toUpperCase());
            Const.MANIP_RHO_VALUE = cfg.getTopDouble("manip_rho_value", Const.MANIP_RHO_VALUE);
            Const.MANIP_DELTA     = cfg.getTopDouble("manip_delta",     Const.MANIP_DELTA);
            System.out.println("[CONFIG] manip_shift=" + Const.MANIP_SHIFT
                    + " manip_rho_mode=" + Const.MANIP_RHO_MODE
                    + " manip_rho_value=" + Const.MANIP_RHO_VALUE
                    + " manip_delta=" + Const.MANIP_DELTA);
            System.out.println("[CONFIG] mu=" + Const.INITIAL_STUBBORNNESS
                    + " epsilon_s=" + Const.OPINION_PREVALENCE
                    + " delta_rho=" + Const.DELTA_PP
                    + " delta_epsilon=" + Const.BC_DEC_RATE);
        }

        this.network.makeNetwork(agentSet);
        System.out.println("finish making network");
    }

    private void setAgents() {
        double[][] tempAdjacencyMatrix = this.network.getAdjacencyMatrix();
        for (int i = 0; i < agentNum; i++) {
            agentSet[i] = new Agent(i);
            agentSet[i].setFollowList(tempAdjacencyMatrix);
        }
    }

    private void setCustomized() {
        this.network = new ReadNetwork(agentNum, Const.READ_NW_PATH);
        this.network.makeNetwork(agentSet);
        System.out.println("finish making network");

        double[][] tempAdjacencyMatrix = this.network.getAdjacencyMatrix();
        for (int i = 0; i < agentNum; i++) {
            agentSet[i] = new Agent(i);
            agentSet[i].setFollowList(tempAdjacencyMatrix);
        }
        GephiReader.readGraphNodes(agentSet, Const.READ_NW_PATH);
    }

    private void errorReport() {
        ASChecker.reportASError();
    }

    // main part of the experimental dynamics
    public void evolve(FeedTrace feedTrace) throws IOException {
        this.ASChecker = new AssertionCheck(agentSet, network, agentNum, t);
        ExpIntervention expIntervention = new ExpIntervention(agentNum, admin.getAdjacencyMatrix());

        // make sure that there are at least one agent for each intrinsic opinion
        // Top three hub users will have different opinions
        double[] opinions = { -1.0, 1.0 };
        List<Integer> topKInfluencers = expIntervention.getTopInfluencers(opinions.length);
        Collections.shuffle(topKInfluencers, randomGenerator.get());
        for (int j = 0; j < opinions.length; j++) {
            int agentId = topKInfluencers.get(j);
            agentSet[agentId].setIntrinsicOpinion(opinions[j]);
            System.out.println("Agent " + agentId + " assigned opinion " + agentSet[agentId].getIntrinsicOpinion());
        }

        // export gexf
        gephi.updateGraph(agentSet, network);
        gephi.exportGraph(0, folerPath);

        // export metrics
        writer.setSimulationStep(0);
        writer.setOpinionVar(analyzer.computeVarianceOpinion(agentSet));
        writer.setOpinionBins(agentSet);
        writer.write();
        writer.writeDegrees(network.getAdjacencyMatrix(), folerPath);

        int followActionNum;
        int unfollowActionNum;
        boolean earlyStop = false;

        for (int step = 1; step <= t; step++) {
            if(step % 1000 == 0) System.out.println("step = " + step);
            followActionNum = 0;
            unfollowActionNum = 0;

            analyzer.clearPostCash();
            analyzer.resetFeedMap();
            writer.clearPostBins();
            writer.setSimulationStep(step);
            List<Post> postList = new ArrayList<>();

            List<Agent> shuffledAgents = new ArrayList<>(Arrays.asList(agentSet));
            Collections.shuffle(shuffledAgents, randomGenerator.get());

            if (step == 20000) {
                List<Integer> targetUsers = expIntervention.getManipulationTarget(agentSet, admin.getAdjacencyMatrix(), Const.NUM_MANIPULATION_TARGETS);
                System.out.println("Target users for manipulation: " + targetUsers);
                if (targetUsers.isEmpty()) {
                    earlyStop = true;
                }
                for (int userId : targetUsers) {
                    agentSet[userId].setTarget();
                }
                if (feedTrace != null && !targetUsers.isEmpty()) {
                    feedTrace.recordOnset(agentSet, targetUsers.get(0));
                }
                openTargetTrace();
            }
            boolean[] targetPosted = new boolean[agentNum]; // which targets posted at this step

            for (Agent agent : shuffledAgents) {
                int agentId = agent.getId();
                agent.setTimeStep(step);
                agent.resetUsed();

                // decide whether to use platform at this step
                if (randomGenerator.get().nextDouble() > agent.getuseProb()) {
                    continue;
                }
                agent.setUsed();

                // admin sets user's feed
                admin.AdminFeedback(agentId, agentSet, step, feedTrace);
                if (!agent.getTarget()) analyzer.setFeedMap(agent);
                agent.updatePostProb();

                /////// repost (like)
                List<Post> repostedPostList = agent.repost();
                for (Post repostedPost : repostedPostList) {
                    repostNetwork[agentId][repostedPost.getPostUserId()]++;
                    PostCash.Delivery delivery = new PostCash.Delivery(repostedPost, agentId);
                    for (int followerId : admin.getFollowers(agentId)) {
                        agentSet[followerId].addToPostCash(delivery);
                    }
                    agentSet[repostedPost.getPostUserId()].receiveLike();
                }

                /////// follow
                int[] followedIds = agent.follow(agentSet);

                /////// unfollow
                int unfollowedId = agent.unfollow();
                if (feedTrace != null && unfollowedId >= 0 && agentSet[unfollowedId].getTarget()) {
                    feedTrace.recordUnfollow(step, agentId, unfollowedId);
                }

                /////// post
                if (randomGenerator.get().nextDouble() < agent.getPostProb()) {
                    Post post = agent.makePost(step);
                    PostCash.Delivery delivery = new PostCash.Delivery(post, agentId);
                    for (int followerId : admin.getFollowers(agentId)) {
                        agentSet[followerId].addToPostCash(delivery);
                    }
                    if (!agent.getTarget()) {
                        writer.setPostBins(post);
                        analyzer.setPostCash(post);
                    } else {
                        targetPosted[agentId] = true;
                    }
                    postList.add(post);
                }

                agent.updateMyself();
                admin.updateAdjacencyMatrix(agentId, followedIds, unfollowedId);
                agent.resetPostCash();
                agent.resetFeed();

                if (followedIds[0] >= 0) { followActionNum++; }
                if (unfollowedId >= 0) { unfollowActionNum++; }
            }

            // step-level invariant check: once per step, not per agent
            ASChecker.assertionChecker(agentSet, admin, agentNum, step);

            if (step % 5000 == 0) {
                double[][] W5k = admin.getAdjacencyMatrix(); // local, discarded after block
                network.setAdjacencyMatrix(W5k);
                gephi.updateGraph(agentSet, network);
                gephi.exportGraph(step, folerPath);
                repostGephi.updateGraph(agentSet, repostNetwork, step);
                repostGephi.exportGraph(step, folerPath);
                for (int[] row : repostNetwork) {
                    Arrays.fill(row, 0);
                }
                writer.writeDegrees(W5k, folerPath);
                writer.writeClusteringCoefficients(analyzer.computeClusteringCoefficients(W5k), folerPath);
            }

            // export metrics
            writer.setOpinionVar(analyzer.computeVarianceOpinion(agentSet));
            analyzer.computePostVariance();
            writer.setPostOpinionVar(analyzer.getPostOpinionVar());
            writer.setFollowUnfollowActionNum(followActionNum, unfollowActionNum);
            writer.setOpinionBins(agentSet);
            writer.setOpinionAvg(analyzer.computeMeanOpinion(agentSet));
            analyzer.computeFeedMetrics(agentSet);
            writer.setFeedMeanArray(analyzer.getFeedMeanArray());
            writer.setFeedVarArray(analyzer.getFeedVarArray());
            analyzer.computeCRateArray(agentSet);
            writer.setCRateMeanArray(analyzer.getCRateMeanArray());
            writer.setCRateVarArray(analyzer.getCRateVarArray());
            analyzer.computeHighComfortRateNumArray(agentSet);
            writer.setHighComfortRateNumArray(analyzer.getHighComfortRateNumArray());
            analyzer.computePostProbMeanArray(agentSet);
            writer.setPostProbMeanArray(analyzer.getPostProbMeanArray());
            writer.write();

            writeTargetTrace(step, targetPosted);
            if (step % 1000 == 0 && step >= 19000) writeAgentSnapshot(step);

            if (earlyStop) {
                System.out.println("[STOP] No manipulation target found; halting simulation at step " + step + ".");
                break;
            }
        }

        writer.flush(); // flush final partial batch
        closeTargetTrace();
    }

    // ── target trace: per-step state/exposure of the manipulation target ──────────────
    // posted           : 1 if the target posted at this step
    // n_followers      : current follower count
    // n_followers_opp  : followers whose opinion lies on the opposite side of 0 from the target direction
    // These allow the realised exposure of the opposing camp (posted x n_followers_opp) to be
    // compared across ablation conditions, independent of the nominal posting probability.
    private void openTargetTrace() {
        try {
            targetTrace = Files.newBufferedWriter(Path.of(folerPath, "target_trace.csv"));
            targetTrace.write("step,target_id,opinion,postProb,posted,n_followers,n_followers_opp,followers_mean_opinion\n");
        } catch (IOException e) {
            throw new UncheckedIOException("Failed to open target trace", e);
        }
    }

    private void writeTargetTrace(int step, boolean[] targetPosted) {
        if (targetTrace == null) return;
        try {
            for (Agent a : agentSet) {
                if (!a.getTarget()) continue;
                int nf = 0, nopp = 0;
                double sum = 0.0;
                for (int fid : admin.getFollowers(a.getId())) {
                    double o = agentSet[fid].getOpinion();
                    nf++;
                    sum += o;
                    if (o * Const.TARGET_DIRECTION < 0) nopp++;
                }
                targetTrace.write(step + "," + a.getId() + "," + a.getOpinion() + "," + a.getPostProb()
                        + "," + (targetPosted[a.getId()] ? 1 : 0) + "," + nf + "," + nopp
                        + "," + (nf > 0 ? sum / nf : Double.NaN) + "\n");
            }
        } catch (IOException e) {
            throw new UncheckedIOException("Failed to write target trace", e);
        }
    }

    private void closeTargetTrace() {
        if (targetTrace == null) return;
        try {
            targetTrace.close();
        } catch (IOException e) {
            throw new UncheckedIOException("Failed to close target trace", e);
        }
    }

    // ── per-agent snapshot (every 1000 steps from 19000) ──────────────────────────────
    // The standard writer only stores a 5-bin opinion histogram, too coarse for polarization
    // indices (R3-5). Full per-agent opinions are stored at snapshot steps instead.
    private void writeAgentSnapshot(int step) {
        Path f = Path.of(folerPath, "agents", "agents_step_" + step + ".csv");
        try (BufferedWriter w = Files.newBufferedWriter(f)) {
            w.write("id,opinion,intrinsic_opinion,stubbornness,bc,postProb,is_target,n_followers\n");
            for (Agent a : agentSet) {
                w.write(a.getId() + "," + a.getOpinion() + "," + a.getIntrinsicOpinion() + "," + a.getStubbornness()
                        + "," + a.getBc() + "," + a.getPostProb() + "," + (a.getTarget() ? 1 : 0)
                        + "," + admin.getFollowers(a.getId()).size() + "\n");
            }
        } catch (IOException e) {
            throw new UncheckedIOException("Failed to write agent snapshot: " + f, e);
        }
    }

    /**
     * Robustness parameters that must be fixed before any object is constructed (array sizes depend on N).
     * Keys (all optional; absent => submitted-model values):
     *   n_agents      : N. The manipulation-target follower threshold is then set to
     *                   follower_threshold_frac * N (default 0.10, the paper's "10% of the population").
     *   max_followees : S_fol.
     */
    private static void applySizeConfig() {
        SimConfig cfg;
        try { cfg = new SimConfig("config.yaml"); } catch (Exception e) { return; }
        Const.MAX_FOLLOW_CAPACITY = cfg.getTopDouble("max_followees", Const.MAX_FOLLOW_CAPACITY);
        int n = (int) cfg.getTopDouble("n_agents", Const.NUM_OF_USER);
        if (n != Const.NUM_OF_USER) {
            Const.NUM_OF_USER = n;
            Const.NUM_OF_SNS_USER = n;
            Const.FOLLOWER_THRESHOLD = (int) Math.round(cfg.getTopDouble("follower_threshold_frac", 0.10) * n);
        }
        System.out.println("[CONFIG] N=" + Const.NUM_OF_USER + " S_fol=" + Const.MAX_FOLLOW_CAPACITY
                + " follower_threshold=" + Const.FOLLOWER_THRESHOLD);
    }

    public static void main(String[] args) throws IOException {

        int seed = Integer.parseInt(args[0]);
        randomGenerator.init(seed);

        if (args.length > 1) {
            Const.TARGET_DIRECTION = Double.parseDouble(args[1]);
        }

        Const.RANDOM_SEED = seed;
        applySizeConfig();
        // optional 3rd arg: experiment tag -> results/<tag>/run_*  (keeps ablation conditions apart)
        String tag = args.length > 2 ? args[2] : "";
        Const.RESULT_FOLDER_PATH = "results/" + (tag.isEmpty() ? "" : tag + "/")
                + "run_" + seed + "_dir_" + Const.TARGET_DIRECTION + "/";

        String[] subfolders = {
            "clusterings",
            "degrees",
            "figures",
            "GEXF",
            "agents",
            "metrics",
            "opinion",
            "posts"
        };

        try {
            Path resultDir = Path.of(Const.RESULT_FOLDER_PATH);
            if (!Files.exists(resultDir)) {
                Files.createDirectories(resultDir);
            }

            for (String sub : subfolders) {
                Path subDir = resultDir.resolve(sub);
                if (!Files.exists(subDir)) {
                    Files.createDirectories(subDir);
                }
            }
        } catch (Exception e) {
            throw new IllegalStateException("Failed to create result folders", e);
        }

        Instant start = Instant.now();

        OpinionDynamics simulator = new OpinionDynamics();
        try (FeedTrace feedTrace = Boolean.getBoolean("feedTrace")
                ? new FeedTrace(Path.of(Const.RESULT_FOLDER_PATH)) : null) {
            simulator.evolve(feedTrace);
        }

        Instant end = Instant.now();

        Duration timeElapsed = Duration.between(start, end);
        long s = timeElapsed.getSeconds();
        long h = s / 3600;
        long m = (s % 3600) / 60;
        long sec = s % 60;

        System.out.printf("Elapsed time:   %02d:%02d:%02d\n", h, m, sec);

        simulator.errorReport();
    }
}
