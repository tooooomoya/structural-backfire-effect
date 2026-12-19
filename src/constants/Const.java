package constants;

public class Const {
    // simulation parameter
    public static final int MAX_SIMULATION_STEP = 40000;
    // N and S_fol are overridable via config.yaml (n_agents / max_followees; JCSO R1 robustness, item R3-6).
    // Defaults reproduce the submitted model. They are set once in main() before any object is built.
    public static int NUM_OF_USER = 1000;
    public static int NUM_OF_SNS_USER = NUM_OF_USER;
    public static int RANDOM_SEED = 0;
    public static double TARGET_DIRECTION = 0;
    public static int FOLLOWER_THRESHOLD = 100;
    public static int NUM_MANIPULATION_TARGETS = 1;

    // Admin feedback parameter
    public static final int MAX_RECOMMENDATION_POST_LENGTH = 100;

    // network parameter
    public static final double CONNECTION_PROB_OF_RANDOM_NW = 0.01;
    
    // agent parameter
    public static final double BOUNDED_CONFIDENCE = 1.0; // initial bc
    public static final double MINIMUM_BC = 0.2;
    public static final double REPOST_PROB = 0.25;
    public static final double POST_COST = 0.0;
    public static final double MU_PARAM = 0.01; // Marginal Utility log func parameter
    public static double OPINION_PREVALENCE = 0.5;
    public static final double INITIAL_OPINION_STD = 0.6;
    public static double MAX_FOLLOW_CAPACITY = 10; // S_fol: max number of followees
    public static double BC_DEC_RATE = 0.99;  // δ_ε: bc decay rate per uncomfortable post; overridable via config
    public static double INITIAL_STUBBORNNESS = 0.8;

    public static final double INITIAL_PP = 0.1; // Prob of Posting
    public static final double MAX_PP = 0.5;
    public static final double MIN_PP = 0.05;

    // ── manipulation ablation (JCSO R1, reviewer 3 item 3) ─────────────────────
    // Defaults reproduce the submitted model exactly (shift on, rho fixed at MAX_PP, delta 0.01).
    // The target's opinion shift and its posting-probability treatment are separable:
    //   FIXED  : rho = MANIP_RHO_VALUE at every update (submitted model uses MAX_PP)
    //   FREE   : rho evolves endogenously like any agent (no intervention on rho)
    //   FREEZE : rho held at the target's own value at manipulation onset
    public enum RhoMode { FIXED, FREE, FREEZE }
    public static boolean MANIP_SHIFT = true;      // false: target follows ordinary Friedkin-Johnsen update
    public static RhoMode MANIP_RHO_MODE = RhoMode.FIXED;
    public static double MANIP_RHO_VALUE = MAX_PP;
    public static double MANIP_DELTA = 0.01;       // Δ: opinion shift per platform access of the target
    public static String EXP_TAG = "";             // optional sub-folder under results/ for non-default conditions
    public static double DELTA_PP = 0.1;          // δ_ρ: posting-prob adjustment rate; overridable via config
    public static final double INCREMENT_PP = 0.1;
    public static final double DECREMENT_PP = INCREMENT_PP;

    public static final double INITIAL_PU = 0.1; // Prob of Using platform (Accessing platform)
    // DEFERRED §8.1: MAX_PU == MIN_PU == INITIAL_PU pins useProb to a constant — adaptive engagement is inert
    public static final double MAX_PU = INITIAL_PU;
    public static final double MIN_PU = INITIAL_PU;
    public static final double INCREMENT_PU = 0.01;
    public static final double DECREMENT_PU = INCREMENT_PU;
    
    // follow parameter
    public static final double FOLLOW_PROB = 0.1;

    // unfollow parameter
    public static final double UNFOLLOW_PROB = 0.1;

    public static final String READ_NW_PATH = "results/temp/step_1000.gexf";

    // result data parameter
    public static final String[] RESULT_LIST = { "opinionVar", "postOpinionVar", "follow", "unfollow", "rewire", "opinionAvg",
    "shannonIndex", "disagreement",
    "feedPostOpinionMean_0", "feedPostOpinionMean_1", "feedPostOpinionMean_2", "feedPostOpinionMean_3", "feedPostOpinionMean_4", "feedPostOpinionVar_0",
    "feedPostOpinionVar_1", "feedPostOpinionVar_2", "feedPostOpinionVar_3", "feedPostOpinionVar_4",
    "cRateMean_0", "cRateMean_1", "cRateMean_2", "cRateMean_3", "cRateMean_4", "cRateVar_0", "cRateVar_1", "cRateVar_2", "cRateVar_3", "cRateVar_4", 
    "highComfortRateNum_0", "highComfortRateNum_1", "highComfortRateNum_2", "highComfortRateNum_3", "highComfortRateNum_4",
    "postProbMean_0", "postProbMean_1", "postProbMean_2", "postProbMean_3", "postProbMean_4"};
    public static String RESULT_FOLDER_PATH = "results";
    public static final int NUM_OF_BINS_OF_POSTS = 5; // % of bins of opinions in posts for analysis
    public static final int NUM_OF_BINS_OF_OPINION = NUM_OF_BINS_OF_POSTS;
    public static final int NUM_OF_BINS_OF_OPINION_FOR_WRITER = NUM_OF_BINS_OF_OPINION;
}
