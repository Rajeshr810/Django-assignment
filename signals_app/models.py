from django.db import models


class Order(models.Model):
    """Simple model used to trigger signals in our demonstrations."""
    name = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name
