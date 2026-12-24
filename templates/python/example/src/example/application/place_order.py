from concurrent.futures import Executor

from example.application.payment_provider import PaymentProvider
from example.domain.order import Order


class PlaceOrder:
    """Places an order without letting a slow or failing payment provider block the customer."""

    def __init__(self, payments: PaymentProvider, timeout_seconds: float, executor: Executor) -> None:
        """Waits at most ``timeout_seconds`` for the payment provider."""
        self._payments = payments
        self._timeout_seconds = timeout_seconds
        self._executor = executor

    def submit(self, order_id: str) -> Order:
        """Paid if the provider confirms within the timeout, otherwise payment pending."""
        order = Order(id=order_id).await_payment()
        payment = self._executor.submit(self._payments.charge, order_id)
        try:
            payment.result(timeout=self._timeout_seconds)
        except Exception:
            payment.cancel()
            return order
        return order.confirm_payment()
