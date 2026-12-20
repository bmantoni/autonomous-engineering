"""Run portable AE tests from a read-only snapshot without Git or nested Docker."""
import contextlib
import os
import re
import unittest


# Only omit cases that exercise real host tools or read historical Git objects.
# Keep exact IDs so new tests in these modules are discovered automatically.
HOST_ONLY = {
    "test_adopt.FrameworkInstallation.test_installed_pair_matches_recorded_release",
    "test_cli_trial.Trial.test_restart",
    "test_cli_trial.Trial.test_block",
    "test_cli_trial.Trial.test_owner",
    "test_cli_trial.Trial.test_acceptance",
    "test_implementation.Implementation.test_generated_diff_applies_to_clean_base",
    "test_independent.Tree.test_exact_snapshot_and_checkout_drift",
    "test_manual_review.OwnerReview.test_check_staged_uses_index_and_trusted_policy",
    "test_planning_context.Checkout.test_agent_can_choose_files_across_the_pinned_tree",
    "test_continuation.ContinuationTests.test_container",
    "test_implementation.Implementation.test_real_offline_check",
    "test_independent.Publication.test_container",
    "test_verification.VerificationTests.test_container",
    "test_worker.WorkerTests.test_container",
}
if os.name == "nt":
    # Local rehearsal may lack symlink privileges. Linux verification must run it.
    HOST_ONLY.add("test_adopt.Adoption.test_linked_directory_is_not_followed")


def portable(suite):
    for case in suite:
        if isinstance(case, unittest.TestSuite):
            yield from portable(case)
        elif case.id().removeprefix("tests.") not in HOST_ONLY:
            yield case


with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
    suite = unittest.TestSuite(portable(unittest.defaultTestLoader.discover("tests", top_level_dir=".")))
    result = unittest.TextTestRunner(stream=sink).run(suite)

for category, problems in (("error", result.errors), ("failure", result.failures),
                           ("skip", result.skipped), ("unexpected_success", result.unexpectedSuccesses)):
    for item in problems:
        case = item[0] if isinstance(item, tuple) else item
        # Never send failure messages, parameter values or tracebacks to the PR.
        name = case.id().split(" ", 1)[0]
        if re.fullmatch(r"tests\.test_\w+\.\w+\.test_\w+", name, re.ASCII):
            print("AE_TEST", category, name)
        else:
            print("AE_TEST", category, "tests.discovery")

if not result.testsRun:
    print("AE_TEST empty tests.discovery")
if not result.testsRun or not result.wasSuccessful() or result.skipped:
    raise SystemExit(1)
print("passed")
