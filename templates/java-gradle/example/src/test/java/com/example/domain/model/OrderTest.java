package com.example.domain.model;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import org.junit.jupiter.api.Test;

class OrderTest {

  @Test
  void newOrderIsNew() {
    assertEquals(OrderStatus.NEW, new Order("o-1").status());
  }

  @Test
  void orderAwaitingPaymentIsPending() {
    Order order = new Order("o-1");

    order.awaitPayment();

    assertEquals(OrderStatus.PAYMENT_PENDING, order.status());
  }

  @Test
  void confirmedPaymentMakesTheOrderPaid() {
    Order order = new Order("o-1");
    order.awaitPayment();

    order.confirmPayment();

    assertEquals(OrderStatus.PAID, order.status());
  }

  @Test
  void anOrderIsPaidOnlyOnce() {
    Order order = new Order("o-1");
    order.confirmPayment();

    assertThrows(IllegalStateException.class, order::confirmPayment);
  }

  @Test
  void onlyNewOrdersAwaitPayment() {
    Order order = new Order("o-1");
    order.awaitPayment();

    assertThrows(IllegalStateException.class, order::awaitPayment);
  }

  @Test
  void idIsKept() {
    assertEquals("o-1", new Order("o-1").id());
  }
}
