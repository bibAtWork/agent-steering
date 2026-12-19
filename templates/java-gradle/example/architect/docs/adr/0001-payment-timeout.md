# 1. Do not let the payment provider block an order

Status: accepted

## Context
The payment provider is slow at times. A customer must get an answer within the time in QA-R2.

## Decision
`PlaceOrder` calls the provider asynchronously and waits at most the payment timeout. Without a
confirmation in time, the order stays "payment pending".

## Consequences
A pending order must be completed later, when the provider confirms.
