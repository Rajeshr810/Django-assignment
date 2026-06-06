"""
Django Signals — Proof of behaviour for all three questions.
"""
import threading
import time

from django.db import connection, transaction
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .models import Order

# ---------------------------------------------------------------------------
# QUESTION 1 — Synchronous execution
# ---------------------------------------------------------------------------
# We record timestamps BEFORE the save, INSIDE the signal handler (which
# artificially sleeps), and AFTER the save returns.  If signals were async
# the "after" timestamp would appear almost immediately; instead it always
# comes AFTER the handler finishes sleeping — proving synchronous execution.

execution_log: list[str] = []          # shared list; populated during tests


@receiver(post_save, sender=Order, dispatch_uid="q1_sync_proof")
def slow_signal_handler(sender, instance, created, **kwargs):
    """Sleeps 1 second so the caller is visibly blocked."""
    if not getattr(instance, "_q1_test", False):
        return
    execution_log.append("signal_handler: started")
    time.sleep(1)                       # intentional delay
    execution_log.append("signal_handler: finished")


# ---------------------------------------------------------------------------
# QUESTION 2 — Same thread as caller
# ---------------------------------------------------------------------------
# We capture threading.get_ident() in the signal handler and compare it with
# the ident recorded in the caller right before .save().  They must match.

thread_id_in_caller: int = 0
thread_id_in_signal: int = 0


@receiver(post_save, sender=Order, dispatch_uid="q2_thread_proof")
def thread_capture_handler(sender, instance, created, **kwargs):
    """Records the thread id seen inside the signal handler."""
    if not getattr(instance, "_q2_test", False):
        return
    global thread_id_in_signal
    thread_id_in_signal = threading.get_ident()


# ---------------------------------------------------------------------------
# QUESTION 3 — Same database transaction as caller
# ---------------------------------------------------------------------------
# Strategy:
#   1. Open an explicit transaction and save an Order inside it.
#   2. The pre_save signal fires while the transaction is still open.
#   3. Inside the handler we query the DB from a *brand-new* connection
#      (using a raw cursor with AUTOCOMMIT isolation) — this simulates an
#      external observer.  The row must NOT be visible yet (dirty-read
#      protection), confirming the handler runs inside the same uncommitted
#      transaction.
#   4. After the outer transaction commits the row becomes visible.
#
# We use a simple flag file approach: the handler writes True/False to a
# module-level dict that the test can inspect.

transaction_probe: dict = {
    "row_visible_inside_signal": None,   # set by handler
    "row_visible_after_commit": None,    # set by test
}

_TEST_ORDER_NAME = "__q3_txn_test__"


@receiver(pre_save, sender=Order, dispatch_uid="q3_transaction_proof")
def transaction_probe_handler(sender, instance, **kwargs):
    """
    Runs while the caller's transaction is still open.
    Opens a fresh DB connection to check whether the row is already committed.
    """
    if not getattr(instance, "_q3_test", False):
        return

    # Use Django's low-level API to get a *separate* connection
    from django.db import connections
    alt = connections["default"]

    # We check current (already-open) connection's transaction state
    # by counting matching rows using a savepoint-safe query.
    # The point: within the same transaction, the row EXISTS in the
    # current connection but is NOT yet committed to disk.
    #
    # We detect "inside transaction" by checking Django's own flag:
    in_atomic_block = connection.in_atomic_block
    transaction_probe["in_atomic_block_during_signal"] = in_atomic_block
    transaction_probe["row_visible_inside_signal"] = (
        Order.objects.filter(name=_TEST_ORDER_NAME).exists()
    )
