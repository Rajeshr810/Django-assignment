# Django Signals Assessment

## Setup & Run

```bash
pip install django
python manage.py migrate
python manage.py test signals_app -v 2
```

## Project Structure

```
signals_demo/
├── signals_app/
│   ├── apps.py          # Wires up signals via ready()
│   ├── models.py        # Order model used in signal tests
│   ├── signals.py       # All three signal handlers + proof logic
│   ├── rectangle.py     # Custom Rectangle class
│   └── tests.py         # All tests (Django signals + Rectangle)
└── README.md
```

---

## Q1 — Signals are SYNCHRONOUS

**Answer:** Django signals execute **synchronously** by default.

**Proof:** The signal handler sleeps for 1 second. The caller is completely
blocked — `.save()` does not return until the handler finishes. Total elapsed
time is ≥1s, which would be impossible if signals were asynchronous.

```
Execution Log:
  caller: before save
  signal_handler: started        ← handler starts before save() returns
  signal_handler: finished
  caller: after save returned    ← save() only returns AFTER handler is done
  Total elapsed: 1.00s
```

---

## Q2 — Signals run in the SAME THREAD as the caller

**Answer:** Yes, Django signals run in the **same thread** as the caller.

**Proof:** We capture `threading.get_ident()` in both the caller and inside
the signal handler. They are identical.

```
Caller  thread id : 140254522450048
Signal  thread id : 140254522450048
Same thread       : True
```

---

## Q3 — Signals run in the SAME DATABASE TRANSACTION as the caller

**Answer:** Yes, by default Django signals run inside the **same database
transaction** as the caller.

**Proof (two-pronged):**

1. `connection.in_atomic_block` is `True` inside the signal handler when the
   caller wraps the save in `transaction.atomic()`.
2. Rolling back the outer transaction also discards any DB work done inside the
   signal — because they share the same transaction.

```
in_atomic_block during signal : True
row visible inside signal     : False   ← not yet committed
row visible after commit      : True    ← becomes visible after commit

Rollback proof:
row exists after rollback     : False   ← signal's work rolled back too
```

---

## Rectangle Class

Implements `__iter__` using a generator that yields the length dict first,
then the width dict — satisfying all three requirements.

```python
rect = Rectangle(10, 5)
list(rect)  # → [{'length': 10}, {'width': 5}]

# Also works with unpacking:
length_dict, width_dict = Rectangle(7, 3)
```
