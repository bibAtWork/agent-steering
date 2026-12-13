package com.example.application;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.example.domain.model.Order;
import com.example.domain.model.OrderStatus;
import java.time.Duration;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;

class PlaceOrderTest {
  private static final Duration TIMEOUT = Duration.ofMillis(200);
  private final ExecutorService executor = Executors.newCachedThreadPool();
  private final CountDownLatch release = new CountDownLatch(1);

  @AfterEach
  void stopProvider() {
    release.countDown();
    executor.shutdownNow();
  }

  @Test
  void confirmedPaymentMakesTheOrderPaid() {
    Order order = new PlaceOrder(orderId -> {}, TIMEOUT, executor).submit("o-1");

    assertEquals(OrderStatus.PAID, order.status());
  }

  @Test
  void failingProviderLeavesThePaymentPending() {
    PaymentProvider failing =
        orderId -> {
          throw new IllegalStateException("provider unavailable");
        };

    Order order = new PlaceOrder(failing, TIMEOUT, executor).submit("o-1");

    assertEquals(OrderStatus.PAYMENT_PENDING, order.status());
  }

  @Test
  void silentProviderLeavesThePaymentPendingAfterTheTimeout() {
    Order order = new PlaceOrder(orderId -> awaitRelease(), TIMEOUT, executor).submit("o-1");

    assertEquals(OrderStatus.PAYMENT_PENDING, order.status());
  }

  @Test
  void interruptedCallerKeepsThePaymentPendingAndTheInterrupt() {
    Thread.currentThread().interrupt();

    Order order = new PlaceOrder(orderId -> awaitRelease(), TIMEOUT, executor).submit("o-1");

    assertTrue(Thread.interrupted());
    assertEquals(OrderStatus.PAYMENT_PENDING, order.status());
  }

  private void awaitRelease() {
    try {
      release.await(10, TimeUnit.SECONDS);
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
    }
  }
}
