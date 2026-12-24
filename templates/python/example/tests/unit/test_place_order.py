import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest

from example.application.place_order import PlaceOrder
from example.domain.order import OrderStatus


class Confirming:
    def charge(self, order_id: str) -> None:
        return None


class Failing:
    def charge(self, order_id: str) -> None:
        raise RuntimeError("provider unavailable")


class Silent:
    def __init__(self, release: threading.Event) -> None:
        self._release = release

    def charge(self, order_id: str) -> None:
        self._release.wait(10)


@pytest.fixture
def release() -> threading.Event:
    return threading.Event()


@pytest.fixture
def executor(release: threading.Event) -> Iterator[ThreadPoolExecutor]:
    pool = ThreadPoolExecutor()
    yield pool
    release.set()
    pool.shutdown()


def test_confirmed_payment_makes_the_order_paid(executor: ThreadPoolExecutor) -> None:
    assert PlaceOrder(Confirming(), 0.2, executor).submit("o-1").status == OrderStatus.PAID


def test_failing_provider_leaves_the_payment_pending(executor: ThreadPoolExecutor) -> None:
    assert PlaceOrder(Failing(), 0.2, executor).submit("o-1").status == OrderStatus.PAYMENT_PENDING


def test_silent_provider_leaves_the_payment_pending_after_the_timeout(
    executor: ThreadPoolExecutor, release: threading.Event
) -> None:
    order = PlaceOrder(Silent(release), 0.2, executor).submit("o-1")

    assert order.status == OrderStatus.PAYMENT_PENDING
