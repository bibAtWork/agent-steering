package com.example.application;

import com.example.domain.model.Order;
import java.time.Duration;
import java.util.Objects;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Executor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

/** Places an order without letting a slow or failing payment provider block the customer. */
public final class PlaceOrder {
  private final PaymentProvider payments;
  private final Duration paymentTimeout;
  private final Executor executor;

  /** Waits at most {@code paymentTimeout} for the payment provider. */
  public PlaceOrder(PaymentProvider payments, Duration paymentTimeout, Executor executor) {
    this.payments = Objects.requireNonNull(payments, "payments");
    this.paymentTimeout = Objects.requireNonNull(paymentTimeout, "paymentTimeout");
    this.executor = Objects.requireNonNull(executor, "executor");
  }

  /** Paid if the provider confirms within the timeout, otherwise payment pending. */
  public Order submit(String orderId) {
    Order order = new Order(orderId);
    order.awaitPayment();
    Runnable charge = () -> payments.charge(orderId);
    CompletableFuture<Void> payment = CompletableFuture.runAsync(charge, executor);
    try {
      payment.get(paymentTimeout.toMillis(), TimeUnit.MILLISECONDS);
      order.confirmPayment();
    } catch (TimeoutException | ExecutionException e) {
      payment.cancel(true);
    } catch (InterruptedException e) {
      payment.cancel(true);
      Thread.currentThread().interrupt();
    }
    return order;
  }
}
