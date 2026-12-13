package com.example.application;

/** Port to the payment provider. Implementations may block; callers limit how long they wait. */
public interface PaymentProvider {

  /** Charges the order and returns once the provider confirms the payment. */
  void charge(String orderId);
}
