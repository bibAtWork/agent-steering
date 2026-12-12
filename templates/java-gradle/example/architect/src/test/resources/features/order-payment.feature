@reliability
Feature: Placing an order while the payment provider is unreliable

  Scenario: Payment provider confirms
    Given the payment provider confirms payments
    When a customer submits an order
    Then the order is "paid" within 2 s

  @QA-R1
  Scenario: Payment provider times out
    Given the payment provider does not respond
    When a customer submits an order
    Then the order is "payment pending" within 2 s
