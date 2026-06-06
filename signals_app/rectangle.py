"""
Custom Classes in Python — Rectangle

Requirements met:
  1. Initialised with length: int and width: int
  2. The instance is iterable
  3. Iteration yields {'length': <value>} first, then {'width': <value>}
"""


class Rectangle:
    def __init__(self, length: int, width: int):
        self.length = length
        self.width = width

    def __iter__(self):
        """
        Makes Rectangle iterable.
        Yields the length dict first, then the width dict — exactly as specified.
        Using a generator here is the cleanest Pythonic approach.
        """
        yield {"length": self.length}
        yield {"width": self.width}

    def __repr__(self):
        return f"Rectangle(length={self.length}, width={self.width})"
