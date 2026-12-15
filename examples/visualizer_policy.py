"""Offline input contract for the first three milestones of visualizer issue 39."""
from autonomous.scoped_worker import Policy

REPO = "bmantoni/thematic-evolution-ai-video-generator"
PROPOSAL = "56911353760a7021958191eaffd54ac1d579b707"
REVIEW = "a9eb609d8262b442236160709d41c947c10b785a"
FILES = ("AGENTS.md", "chain_flux.py", "storyboard_timing.py", "flux-fp16-image-to-image.json",
         "tests/test_storyboard_timing.py", "storyboard_unified_demo.json")
SEED = ("samples/seed1.png",)
TARGET = "samples/storyboard_modal_proof.json"
POLICIES = (
    Policy(REPO, 39, PROPOSAL, 1, FILES, SEED),
    Policy(REPO, 39, PROPOSAL, 2, FILES, SEED, TARGET),
    Policy(REPO, 39, PROPOSAL, 3, FILES + (TARGET,), SEED),
)
