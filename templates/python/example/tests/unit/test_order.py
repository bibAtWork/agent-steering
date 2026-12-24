import pytest
from pydantic import ValidationError

from example.domain.order import Order, OrderStatus


def test_new_order_is_new() -> None:
    assert Order(id="o-1").status == OrderStatus.NEW


def test_order_awaiting_payment_is_pending() -> None:
    assert Order(id="o-1").await_payment().status == OrderStatus.PAYMENT_PENDING


def test_confirmed_payment_makes_the_order_paid() -> None:
    assert Order(id="o-1").await_payment().confirm_payment().status == OrderStatus.PAID


def test_an_order_is_paid_only_once() -> None:
    paid = Order(id="o-1").confirm_payment()

    with pytest.raises(ValueError, match="already paid"):
        paid.confirm_payment()


def test_only_new_orders_await_payment() -> None:
    pending = Order(id="o-1").await_payment()

    with pytest.raises(ValueError, match="expected new"):
        pending.await_payment()


def test_an_order_needs_an_id() -> None:
    with pytest.raises(ValidationError):
        Order(id="")
