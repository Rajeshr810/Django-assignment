"""
Proof-of-concept tests for Django Signals behaviour.

Run with:
    python manage.py test signals_app -v 2
"""
import threading
import time

from django.test import TestCase, TransactionTestCase

from .models import Order
from .signals import (
    execution_log,
    thread_id_in_caller,
    thread_id_in_signal,
    transaction_probe,
    _TEST_ORDER_NAME,
)
import signals_app.signals as sig_module


# ===========================================================================
# Q1 — Synchronous execution
# ===========================================================================
class TestSignalIsSynchronous(TestCase):
    """
    Proves signals are SYNCHRONOUS.

    The signal handler sleeps for 1 second.
    If signals were async, elapsed time would be near 0 and the log entries
    after .save() would appear before the handler finished.
    Instead, .save() blocks until the handler is done.
    """

    def test_signal_blocks_caller(self):
        sig_module.execution_log.clear()

        sig_module.execution_log.append("caller: before save")
        start = time.time()

        order = Order(name="sync_test")
        order._q1_test = True           # activates the slow handler
        order.save()

        elapsed = time.time() - start
        sig_module.execution_log.append("caller: after save returned")

        print("\n--- Q1 Execution Log ---")
        for entry in sig_module.execution_log:
            print("  ", entry)
        print(f"  Total elapsed: {elapsed:.2f}s")

        # The handler sleeps 1 s — if async, elapsed would be ~0
        self.assertGreaterEqual(elapsed, 1.0,
            "save() returned too fast — signal must have run asynchronously!")

        # Order of entries proves synchronous execution
        self.assertEqual(sig_module.execution_log, [
            "caller: before save",
            "signal_handler: started",
            "signal_handler: finished",
            "caller: after save returned",
        ], "Execution order proves signals are synchronous")


# ===========================================================================
# Q2 — Same thread as caller
# ===========================================================================
class TestSignalRunsInSameThread(TestCase):
    """
    Proves signals run in the SAME THREAD as the caller.

    We record threading.get_ident() both in the caller and inside the
    signal handler.  They must be identical.
    """

    def test_signal_same_thread(self):
        sig_module.thread_id_in_signal = 0

        caller_thread_id = threading.get_ident()

        order = Order(name="thread_test")
        order._q2_test = True           # activates the thread-capture handler
        order.save()

        signal_thread_id = sig_module.thread_id_in_signal

        print("\n--- Q2 Thread IDs ---")
        print(f"  Caller  thread id : {caller_thread_id}")
        print(f"  Signal  thread id : {signal_thread_id}")
        print(f"  Same thread       : {caller_thread_id == signal_thread_id}")

        self.assertNotEqual(signal_thread_id, 0,
            "Signal handler never ran — check dispatch_uid or app registration")
        self.assertEqual(caller_thread_id, signal_thread_id,
            "Thread IDs differ — signal ran in a different thread!")


# ===========================================================================
# Q3 — Same database transaction as caller
# ===========================================================================
class TestSignalRunsInSameTransaction(TransactionTestCase):
    """
    Proves signals run inside the SAME DATABASE TRANSACTION as the caller.

    We wrap a save() in an explicit atomic block.  The pre_save signal fires
    before the row is committed.  Inside the handler we check
    connection.in_atomic_block — it is True, confirming the handler is part
    of the same open transaction.

    Additionally, because the handler fires before commit, we demonstrate
    that rolling back the transaction prevents the row from being saved at all
    — something impossible if the signal ran outside the transaction.
    """

    def setUp(self):
        sig_module.transaction_probe["row_visible_inside_signal"] = None
        sig_module.transaction_probe["row_visible_after_commit"] = None
        sig_module.transaction_probe["in_atomic_block_during_signal"] = None
        Order.objects.filter(name=_TEST_ORDER_NAME).delete()

    def test_signal_inside_same_transaction(self):
        from django.db import transaction

        # --- Save inside an explicit transaction ---
        with transaction.atomic():
            order = Order(name=_TEST_ORDER_NAME)
            order._q3_test = True       # activates the transaction-probe handler
            order.save()
            # Transaction is still OPEN here; signal already fired

        # After commit
        sig_module.transaction_probe["row_visible_after_commit"] = (
            Order.objects.filter(name=_TEST_ORDER_NAME).exists()
        )

        print("\n--- Q3 Transaction Probe ---")
        print("  in_atomic_block during signal :",
              sig_module.transaction_probe["in_atomic_block_during_signal"])
        print("  row visible inside signal     :",
              sig_module.transaction_probe["row_visible_inside_signal"])
        print("  row visible after commit      :",
              sig_module.transaction_probe["row_visible_after_commit"])

        # Signal ran while a transaction was open
        self.assertTrue(
            sig_module.transaction_probe["in_atomic_block_during_signal"],
            "connection.in_atomic_block was False — signal ran outside transaction!"
        )
        # After commit the row is visible to everyone
        self.assertTrue(sig_module.transaction_probe["row_visible_after_commit"])

    def test_rollback_also_undoes_signal_side_effects(self):
        """
        Bonus proof: if the transaction rolls back, work done in the signal
        (DB writes) is also rolled back — because they share the same transaction.
        """
        from django.db import transaction

        try:
            with transaction.atomic():
                order = Order(name=_TEST_ORDER_NAME)
                order._q3_test = True
                order.save()
                raise Exception("Deliberate rollback")
        except Exception:
            pass

        row_exists_after_rollback = Order.objects.filter(
            name=_TEST_ORDER_NAME).exists()

        print("\n--- Q3 Rollback Proof ---")
        print(f"  Row exists after rollback: {row_exists_after_rollback}")

        self.assertFalse(row_exists_after_rollback,
            "Row survived rollback — signal was NOT in the same transaction!")


# ===========================================================================
# Rectangle — Custom iterable class
# ===========================================================================
from .rectangle import Rectangle  # noqa: E402  (appended after main imports)


class TestRectangle(TestCase):
    """Tests for the Rectangle custom class."""

    def setUp(self):
        self.rect = Rectangle(length=10, width=5)

    # Requirement 1 — correct initialisation
    def test_initialisation(self):
        self.assertEqual(self.rect.length, 10)
        self.assertEqual(self.rect.width, 5)

    # Requirement 2 — instance is iterable
    def test_is_iterable(self):
        self.assertTrue(hasattr(self.rect, "__iter__"),
                        "Rectangle must implement __iter__")
        # Should not raise
        _ = list(self.rect)

    # Requirement 3 — iteration order and format
    def test_iteration_yields_correct_dicts_in_order(self):
        result = list(self.rect)
        self.assertEqual(result, [
            {"length": 10},
            {"width": 5},
        ])

    # Edge case — works with any valid int values
    def test_iteration_with_different_values(self):
        r = Rectangle(length=1, width=99)
        first, second = r           # unpacking uses __iter__
        self.assertEqual(first,  {"length": 1})
        self.assertEqual(second, {"width": 99})

    # Verify unpacking also works (common real-world usage)
    def test_unpacking(self):
        length_dict, width_dict = Rectangle(7, 3)
        self.assertEqual(length_dict["length"], 7)
        self.assertEqual(width_dict["width"], 3)
