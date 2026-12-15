"""Trusted checks for the three approved local milestones of visualizer issue 39."""
import json
from autonomous.verification import Check
from examples.visualizer_policy import POLICIES


INVENTORY = r"""
import ast, json, sys
packet = json.load(sys.stdin)
files = packet["files"]
source = files["chain_flux.py"]
program = ast.parse(source)
timing = ast.parse(files["storyboard_timing.py"])
tests = ast.parse(files["tests/test_storyboard_timing.py"])
workflow = json.loads(files["flux-fp16-image-to-image.json"])
demo = json.loads(files["storyboard_unified_demo.json"])
calls = [node for node in ast.walk(program) if isinstance(node, ast.Call)]
assignments = [node for node in ast.walk(program) if isinstance(node, ast.Assign)]
preview = [ast.unparse(node) for node in calls if ast.unparse(node.func) == "subprocess.run"]
print(json.dumps({
    "seed_blob": files["samples/seed1.png"]["blob"],
    "sampler": workflow["56:52"]["class_type"],
    "fixed_default": any(k.arg == "seed_mode" and isinstance(k.value, ast.Constant)
                         and k.value.value == "fixed" for c in calls for k in c.keywords),
    "feedback_assignment": any(ast.unparse(a).startswith("im = stabilize(generated, transformed,")
                               for a in assignments),
    "timing": any(isinstance(f, ast.FunctionDef) and f.name == "generation_due"
                  for f in timing.body),
    "frame_count": any(ast.unparse(a) == "n = math.ceil(fps * duration)" for a in assignments),
    "h264_preview": any(all(t in line for t in ("ffmpeg", "libx264", "fps={outfps}", "yuv420p"))
                        for line in preview),
    "timing_tests": any(isinstance(t, ast.FunctionDef) and "frame_rounding" in t.name
                        for t in ast.walk(tests)),
    "demo_version": demo["storyboard_version"],
    "repo_instructions": bool(files["AGENTS.md"].strip()),
    "report_only": packet["candidate"]["content"] is None and packet["candidate"]["path"] is None
}))
"""

CHECK = Check(POLICIES[0], "visualizer-static-inventory", INVENTORY, dict(
    seed_blob="462f4a3d4436546fecc9efb7c82d7ce02e55f935", sampler="KSampler",
    fixed_default=True, feedback_assignment=True, timing=True, frame_count=True,
    h264_preview=True, timing_tests=True, demo_version=2, repo_instructions=True, report_only=True))

PROOF_COMMIT = "8b6e8beb2a620d604ddde6e5646a0e5154522fa7"
TEMPLATE = dict(storyboard_version=2, start_image="samples/seed1.png", duration=1,
                generation_fps=4, output_fps=24, music=dict(enabled=False, bpm=120),
                interpolation=dict(enabled=False))
EVENT = dict(seconds=0, seed=12345, seed_mode="fixed", zoom=1, feedback_blend=1, color_coherence=0)


def storyboard(files):
    first = json.loads(files["storyboard_unified_demo.json"])["timeline"][0]
    return dict(TEMPLATE, timeline=[dict(EVENT, prompt=first["prompt"], denoise=first["denoise"])])


BOARD = """
import json, sys
sys.path.insert(0, "/opt/proof")
from tools.verify_recursive_preview import contract
packet = json.load(sys.stdin)
event = contract(json.loads(packet["candidate"]["content"]))
print(json.dumps({"seed": event["seed"], "mode": event["seed_mode"], "seconds": 1}))
"""

PREVIEW = """
import json, sys
sys.path.insert(0, "/opt/proof")
from tools.verify_recursive_preview import verify
packet = json.load(sys.stdin)
print(json.dumps(verify(json.loads(packet["files"]["samples/storyboard_modal_proof.json"]))))
"""

CHECKS = (CHECK, Check(POLICIES[1], "fixed-seed-storyboard", BOARD,
                       dict(seed=12345, mode="fixed", seconds=1)),
          Check(POLICIES[2], "recursive-preview-fixture", PREVIEW, dict(
              fixture=True, recursive_inputs=4, fixed_seed=12345, frames=24, fps=24,
              width=1024, height=576, seconds=1, codec="h264", repeats=6)))
