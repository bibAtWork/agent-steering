package com.example.domain.model;

import java.util.Objects;

/** An order placed by a customer. */
public final class Order {
  private final String id;
  private OrderStatus status = OrderStatus.NEW;

  /** Creates a new order with the given id. */
  public Order(String id) {
    this.id = Objects.requireNonNull(id, "id");
  }

  /** The order's id. */
  public String id() {
    return id;
  }

  /** The current status in the order's lifecycle. */
  public OrderStatus status() {
    return status;
  }

  /** The payment provider has not confirmed the payment yet. */
  public void awaitPayment() {
    requireStatus(OrderStatus.NEW);
    status = OrderStatus.PAYMENT_PENDING;
  }

  /** The payment provider confirmed the payment. */
  public void confirmPayment() {
    if (status == OrderStatus.PAID) {
      throw new IllegalStateException("order " + id + " is already paid");
    }
    status = OrderStatus.PAID;
  }

  private void requireStatus(OrderStatus expected) {
    if (status != expected) {
      throw new IllegalStateException("order " + id + " is " + status + ", expected " + expected);
    }
  }
}
