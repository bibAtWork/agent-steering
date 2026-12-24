"""Steps for order placement. The payment provider is a fault-injecting fake at the port."""

import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest
from pytest_bdd import given, parsers, then, when

from example.application.place_order import PlaceOrder
from example.domain.order import Order, OrderStatus

PAYMENT_TIMEOUT_SECONDS = 0.5


class World:
    def __init__(self) -> None:
        self.release = threading.Event()
        self.silent = False
        self.order: Order | None = None
        self.elapsed = 0.0

    def charge(self, order_id: str) -> None:
        if self.silent:
            self.release.wait(10)


@pytest.fixture
def world() -> Iterator[World]:
    state = World()
    yield state
    state.release.set()


@given("the payment provider confirms payments")
def confirms(world: World) -> None:
    world.silent = False


@given("the payment provider does not respond")
def does_not_respond(world: World) -> None:
    world.silent = True


@when("a customer submits an order")
def submits(world: World) -> None:
    executor = ThreadPoolExecutor()
    start = time.monotonic()
    world.order = PlaceOrder(world, PAYMENT_TIMEOUT_SECONDS, executor).submit("o-1")
    world.elapsed = time.monotonic() - start
    executor.shutdown(wait=False)


@then(parsers.parse('the order is "{status}" within {seconds:d} s'))
def order_is_within(world: World, status: str, seconds: int) -> None:
    assert world.order is not None
    assert world.order.status == OrderStatus(status)
    assert world.elapsed < seconds
