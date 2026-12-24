from typing import Protocol


class PaymentProvider(Protocol):
    """Port to the payment provider. Implementations may block; callers limit how long they wait."""

    def charge(self, order_id: str) -> None:
        """Charges the order and returns once the provider confirms the payment."""
