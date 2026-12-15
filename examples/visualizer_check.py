"""Static inventory for milestone one. Never import or execute caller source."""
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
