from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class OrderStatus(StrEnum):
    """Lifecycle of an order."""

    NEW = "new"
    PAYMENT_PENDING = "payment pending"
    PAID = "paid"


class Order(BaseModel):
    """An order placed by a customer. Each step returns a new order."""

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    id: str = Field(min_length=1)
    status: OrderStatus = OrderStatus.NEW

    def await_payment(self) -> "Order":
        """The payment provider has not confirmed the payment yet."""
        if self.status != OrderStatus.NEW:
            raise ValueError(f"order {self.id} is {self.status}, expected {OrderStatus.NEW}")
        return self.model_copy(update={"status": OrderStatus.PAYMENT_PENDING})

    def confirm_payment(self) -> "Order":
        """The payment provider confirmed the payment."""
        if self.status == OrderStatus.PAID:
            raise ValueError(f"order {self.id} is already paid")
        return self.model_copy(update={"status": OrderStatus.PAID})
