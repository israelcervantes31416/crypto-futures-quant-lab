import unittest

from b24alpha.gates import (
    B24GateError,
    assert_demo_may_start,
    assert_shadow_may_start,
    assert_test_may_open,
    assert_validation_may_open,
)
from b24alpha.safety import (
    B24SafetyError,
    DEMO_HOST,
    MAINNET_HOST,
    ShadowNoOrderBroker,
    assert_demo_host,
)


class B24SafetyTests(unittest.TestCase):
    def test_demo_host_is_exact_and_mainnet_is_rejected(self):
        self.assertEqual(assert_demo_host(DEMO_HOST), DEMO_HOST)
        for host in (MAINNET_HOST, "https://example.com", DEMO_HOST + ".evil"):
            with self.assertRaises(B24SafetyError):
                assert_demo_host(host)

    def test_shadow_cannot_send_or_cancel_orders(self):
        broker = ShadowNoOrderBroker()
        self.assertFalse(broker.order_transmission)
        self.assertFalse(broker.credentials_allowed)
        with self.assertRaises(B24SafetyError):
            broker.submit_order(symbol="BTCUSDT")
        with self.assertRaises(B24SafetyError):
            broker.cancel_order(symbol="BTCUSDT")


class B24GateMutationTests(unittest.TestCase):
    def test_validation_without_train_pass_is_rejected(self):
        with self.assertRaises(B24GateError):
            assert_validation_may_open({
                "state": "B24_NO_PASS",
                "passers": [],
                "validation_opened": False,
                "sealed_splits_opened": [],
            })

    def test_validation_reuse_is_rejected(self):
        with self.assertRaises(B24GateError):
            assert_validation_may_open({
                "state": "TRAIN_PASS",
                "passers": ["CANDIDATE"],
                "validation_opened": True,
                "sealed_splits_opened": ["VALIDATION"],
            })

    def test_test_without_validation_pass_or_reuse_is_rejected(self):
        with self.assertRaises(B24GateError):
            assert_test_may_open({
                "state": "B24_VALIDATION_FAIL",
                "test_opened": False,
                "candidate_changed_after_train": False,
            })
        with self.assertRaises(B24GateError):
            assert_test_may_open({
                "state": "B24_VALIDATION_PASS",
                "test_opened": True,
                "candidate_changed_after_train": False,
            })

    def test_shadow_and_demo_require_full_preconditions(self):
        with self.assertRaises(B24GateError):
            assert_shadow_may_start({
                "state": "B24_TEST_PASS",
                "replay_runtime_parity_pass": False,
            })
        with self.assertRaises(B24GateError):
            assert_demo_may_start({
                "state": "B24_SHADOW_PASS",
                "account_flat": True,
                "unknowns": 1,
            })


if __name__ == "__main__":
    unittest.main()
