package com.example.bdd;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.example.application.PaymentProvider;
import com.example.application.PlaceOrder;
import com.example.domain.model.Order;
import com.example.domain.model.OrderStatus;
import io.cucumber.java.After;
import io.cucumber.java.en.Given;
import io.cucumber.java.en.Then;
import io.cucumber.java.en.When;
import java.time.Duration;
import java.util.Locale;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/** Steps for order placement. The payment provider is a fault-injecting fake at the port. */
public class OrderSteps {
  private static final Duration PAYMENT_TIMEOUT = Duration.ofMillis(500);
  private final ExecutorService executor = Executors.newCachedThreadPool();
  private final CountDownLatch release = new CountDownLatch(1);
  private PaymentProvider provider = orderId -> {};
  private Order order;
  private Duration elapsed;

  @Given("the payment provider confirms payments")
  public void thePaymentProviderConfirmsPayments() {
    provider = orderId -> {};
  }

  @Given("the payment provider does not respond")
  public void thePaymentProviderDoesNotRespond() {
    provider = orderId -> awaitRelease();
  }

  @When("a customer submits an order")
  public void aCustomerSubmitsAnOrder() {
    long start = System.nanoTime();
    order = new PlaceOrder(provider, PAYMENT_TIMEOUT, executor).submit("o-1");
    elapsed = Duration.ofNanos(System.nanoTime() - start);
  }

  @Then("the order is {string} within {int} s")
  public void theOrderIsWithin(String status, int seconds) {
    OrderStatus expected = OrderStatus.valueOf(status.toUpperCase(Locale.ROOT).replace(' ', '_'));
    assertEquals(expected, order.status());
    assertTrue(elapsed.compareTo(Duration.ofSeconds(seconds)) < 0, "took " + elapsed);
  }

  @After
  public void stopProvider() {
    release.countDown();
    executor.shutdownNow();
  }

  private void awaitRelease() {
    try {
      release.await(10, TimeUnit.SECONDS);
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
    }
  }
}
