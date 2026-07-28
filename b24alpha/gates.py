"""Irreversible B24 stage guards. These validate authority; they grant none."""
from __future__ import annotations


class B24GateError(RuntimeError):
    pass


def assert_validation_may_open(train_result: dict) -> None:
    if train_result.get("state") != "TRAIN_PASS":
        raise B24GateError("VALIDATION requires B24 TRAIN_PASS")
    if not train_result.get("passers"):
        raise B24GateError("VALIDATION requires at least one frozen TRAIN passer")
    if train_result.get("validation_opened"):
        raise B24GateError("VALIDATION is exact-once and already opened")
    if train_result.get("sealed_splits_opened"):
        raise B24GateError("unexpected sealed split history before VALIDATION")


def assert_test_may_open(validation_result: dict) -> None:
    if validation_result.get("state") != "B24_VALIDATION_PASS":
        raise B24GateError("TEST requires B24_VALIDATION_PASS")
    if validation_result.get("test_opened"):
        raise B24GateError("TEST is exact-once and already opened")
    if validation_result.get("candidate_changed_after_train"):
        raise B24GateError("candidate changed after TRAIN")


def assert_shadow_may_start(test_result: dict) -> None:
    if test_result.get("state") != "B24_TEST_PASS":
        raise B24GateError("shadow requires B24_TEST_PASS")
    if not test_result.get("replay_runtime_parity_pass"):
        raise B24GateError("shadow requires replay/runtime parity")


def assert_demo_may_start(shadow_result: dict) -> None:
    if shadow_result.get("state") != "B24_SHADOW_PASS":
        raise B24GateError("Demo requires B24_SHADOW_PASS")
    if not shadow_result.get("account_flat"):
        raise B24GateError("Demo cutover requires a flat account")
    if shadow_result.get("unknowns", 1) != 0:
        raise B24GateError("Demo cutover requires zero unknowns")
